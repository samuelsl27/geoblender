# SPDX-License-Identifier: GPL-3.0-or-later
"""El plan de avances en Blender: la orden «Plan de avances…» y los diálogos cortos de cada fila (spec 022, T42; HU-022-2; RF-022-08, 10, 15, 28; plan 022 §5.3.3 y §5.5; D-4 a D-7, D-15, D-19; UI-01 a UI-04, UI-07, UI-09,
UI-13, UI-15, UI-18, UI-19, UI-21, UI-28, UI-29).

**«Plan de avances…»** (:class:`GEOBLENDER_OT_res_edit_stages`, ``geoblender.res_edit_stages``) no es un diálogo: lee el plan en la vista y abre/enfoca **el panel** (``bl.ui.plan_panels``: la barra N, pestaña «Planificación», y su
ventana con ``wm.call_panel``) con **los planes del proyecto** y, del elegido, tres listas —periodos, frentes, rellenos y escombreras— y la caja «Producción y restauración». El panel enseña lo ya leído y **no escribe**:
cada botón abre **un diálogo corto por fila** (≤ 7 campos, UI-01), que llama a ``reserves.plan_store.edit_plan`` (``res.edit_plan``: el dominio lo valida todo antes de escribir y **no escribe nada** si algo no vale: los
repartos que no suman 100 % —con el periodo y la suma—, los dominios que se solapan, las magnitudes, los rangos).

- ``geoblender.res_edit_plan_plan``: el nombre de un plan (nuevo o renombrado; el código no cambia nunca);
- ``geoblender.res_edit_plan_period``: un periodo —su nombre, «por duración» (años), «por objetivo» (t o m³) o «el resto»— **y el reparto de cada frente en él** (el dominio exige que sumen 100 % por periodo: se
  escriben a la vez, en una sola edición);
- ``geoblender.res_edit_plan_front``: un frente —su nombre, las fases de su dominio (una lista), su modo, su azimut de avance, su capa de arranque, su perfil de banco y su superficie final— y, plegada, su cota de
  referencia (CALCULADA; se puede fijar). Un frente nuevo nace con el 100 % del objetivo de cada periodo si es el único y con el 0 % si ya hay otros (el único valor que mantiene la suma; el reparto se escribe después
  en cada periodo, y el diálogo lo dice);
- ``geoblender.res_edit_plan_fill``: un relleno del hueco o una escombrera —su nombre, su clase, su periodo y su superficie declarada—;
- ``geoblender.res_edit_plan_production`` (``part``): **la producción** (fecha de inicio, magnitud t o m³ y producción por año; plegados, el año de cálculo y la tolerancia de calibración, ADOPTADOS «sin confirmar») o **la
  restauración** (retraso, ángulo de transición y radio de revuelta, sin valor por defecto);
- ``geoblender.res_remove_plan_item``: quitar un plan, un periodo, un frente o un relleno (con su confirmación, que dice lo que se pierde: UI-15).

**Los valores se declaran en un solo sitio** (UI-29): el origen de la caja «Origen de los valores» del panel (su tipo —**HIPÓTESIS** por defecto, lo seguro: UI-21—, fuente, quién decide y motivo) vale para lo que escribe cada
diálogo; los diálogos lo dicen en una línea. Los valores son **parámetros de la versión activa** (RF-009-24: la versión ha de ser editable) con su tipo, su origen y su historial (RF-008-01); los decimales son
``StringProperty`` (regla 4 de ``AGENTS.md``), con coma o punto. Cancelar (y Esc) no escribe nada (UI-16, UI-18).
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty

from ...core import i18n
from ...core.constraints.model import constraint_code
from ...core.errors import GeoblenderError
from ...core.i18n import tr
from ...core.params import ParamError
from ...core.params import render as render_param
from ...core.provenance.undo import UndoKind
from ...reserves import provenance as res_provenance
from ...reserves.params import plan_key
from ..props import res as res_props
from ..scene import undo_watch
from ..scene import versions as scene_versions
from ..ui import plan_panels
from ..ui import provenance as ui_provenance
from ..ui.commands import catalog, command_idname, described, with_note
from ..ui.commands import text as command_text
from ..ui.res_panels import record_text
from . import res_plan
from .core_provenance import SESSION, ensure_ready, error_text, open_version_dialog, version_required_text
from .des import _FIELD, _HIDDEN, TRANSLATION_CONTEXT, ProfileFormError, typed_number

if TYPE_CHECKING:  # al ejecutarse las importa cada función que las usa: habilitar no las carga (T52; RNF-001-03)
    from ...reserves import plan_store
    from ...reserves.plan_model import Fill, Front, Period, Plan

LOGGER = logging.getLogger("geoblender.bl.ops")

STAGES = res_plan.STAGES
EDIT_PLAN = plan_panels.EDIT_PLAN
EDIT_PERIOD = plan_panels.EDIT_PERIOD
EDIT_FRONT = plan_panels.EDIT_FRONT
EDIT_FILL = plan_panels.EDIT_FILL
EDIT_PRODUCTION = plan_panels.EDIT_PRODUCTION
REMOVE_ITEM = plan_panels.REMOVE_ITEM
INTERNAL: tuple[str, ...] = (EDIT_PLAN, EDIT_PERIOD, EDIT_FRONT, EDIT_FILL, EDIT_PRODUCTION, REMOVE_ITEM)
"""Las órdenes internas del panel (sin entrada de menú: se lanzan desde sus botones)."""
DIALOG_WIDTH = res_plan.DIALOG_WIDTH
NONE = plan_panels.NOT_SHOWN
"""«Sin elegir» de una lista de un diálogo (un campo que se declara después)."""
MAX_CODE_ON_ROW = 18
"""Lo más largo que puede ser el código de un frente para decirse en la fila de «Fases del dominio del frente»; uno más largo va en su propia fila (UI-28)."""
MAX_DOMAIN_ROWS = 4
"""Las filas que enseña la lista de fases del dominio de un frente antes de desplazarse (cuenta como un solo campo)."""

PERIOD_MODE_ITEMS = [
    (NONE, "Mode not chosen", "The way of defining the period is declared later"),
    ("YEARS", "By duration", "The period lasts the years you write; its target is the production times its duration"),
    ("TARGET", "By target", "The period has the target you write, in tonnes or cubic metres; its duration is the target over the production"),
    ("REST", "The rest", "The last period: it takes what is left until the domains of the fronts run out"),
]
FRONT_MODE_ITEMS = [
    (NONE, "Mode not chosen", "The way the front advances is declared later"),
    ("AZIMUTH", "By azimuth", "The front advances along a line from its start layer in the azimuth you write"),
    ("DISTANCE", "By distance", "The front advances by the distance inside the enclosure from its start layer"),
]
FILL_KIND_ITEMS = [
    (NONE, "Class not chosen", "Choose whether it is the fill of the hole or a dump"),
    ("FILL", "Hole fill", "Fill of the hole left by the excavation"),
    ("DUMP", "Dump", "Dump where the waste is deposited"),
]
MAGNITUDE_ITEMS = [
    ("T", "Tonnes", "The production calibrates the tonnes of useful material in situ (the default)"),
    ("M3", "Cubic metres", "The production calibrates the cubic metres excavated"),
]
PART_ITEMS = [
    ("PRODUCTION", "Production", "Start date, magnitude and yearly production of the plan"),
    ("RESTORATION", "Restoration", "Lag and transition angle of the progressive restoration and turning radius of the roads"),
]
REMOVE_ITEMS = [
    ("PLAN", "Advances plan", "An advances plan"),
    ("PERIOD", "Period", "A period of the plan"),
    ("FRONT", "Mining front", "A front of the plan"),
    ("FILL", "Fill or dump", "A fill or a dump of the plan"),
]
_MODES = {"YEARS": "years", "TARGET": "target", "REST": "rest", NONE: None}
_MODES_BACK = {"years": "YEARS", "target": "TARGET", "rest": "REST", None: NONE}
_FRONT_MODES = {"AZIMUTH": "azimuth", "DISTANCE": "distance", NONE: None}
_FRONT_MODES_BACK = {"azimuth": "AZIMUTH", "distance": "DISTANCE", None: NONE}
_FILL_KINDS = {"FILL": "fill", "DUMP": "dump"}


class PlanFormError(ProfileFormError):
    """Lo que impide guardar el plan con lo escrito en el diálogo (ya en el idioma de Geoblender)."""


# --- Las listas vivas de los diálogos ------------------------------------------------------------------------------------------------------

_PERIODS: list[tuple[str, str, str]] = []
_ITEMS: dict[str, list[tuple[str, str, str]]] = {}


def _items(key: str, found: list[tuple[str, str, str]], about: str) -> list[tuple[str, str, str]]:
    """La lista ``found`` precedida por «—» (sin elegir; UI-21: nada se elige por la persona); sin nada que elegir, el porqué en la descripción de «—»."""
    real = [item for item in found if item[0] != NONE]
    _ITEMS[key] = [(NONE, NONE, about if real or not found else found[0][2]), *real]
    return _ITEMS[key]


def start_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las capas de líneas y de puntos del proyecto, con su nombre sin el prefijo de su familia (UI-04), precedidas por «—»."""
    return _items("start", plan_panels.choices().starts, tr("Not chosen: choose the layer that says where the front starts"))


def profile_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los perfiles de banco del proyecto con el nombre que les dio la persona (el código del perfil es el valor), precedidos por «—»."""
    return _items("profile", plan_panels.choices().profiles, tr("Not chosen: choose the bench profile of the front"))


def surface_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las superficies del proyecto y de la versión activa, precedidas por «—»."""
    return _items("surface", plan_panels.choices().surfaces, tr("Not chosen: choose a surface"))


def period_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los periodos del plan elegido (por el nombre que les dio la persona; el código es el valor), de lo ya leído; sin ninguno, «—» con su porqué."""
    shown = plan_panels.plan_view()
    about = tr("Period of the plan")
    found = [(item.code, item.name, about) for item in shown.plan_periods] if shown is not None else []
    _PERIODS[:] = found or [(NONE, NONE, tr("The plan has no periods: add them first"))]
    return _PERIODS


# --- Lo común ------------------------------------------------------------------------------------------------------------------------------


def _call_panel(name: str) -> set[str]:
    """Abre la ventana emergente ``name`` con ``wm.call_panel`` (sigue abierta aunque el ratón salga de ella); un panel que no está registrado, nada."""
    if getattr(bpy.types, name, None) is None:
        return {"CANCELLED"}
    return set(bpy.ops.wm.call_panel(name=name, keep_open=True))


def _no_phases_text() -> str:
    """Lo que dice el diálogo de un frente cuando la lista de fases está vacía (la versión activa no tiene partición; UI-13, A-8): por qué no se puede guardar y dónde definirlas (el camino del menú, del catálogo)."""
    return tr("There are no phases in this version, so the front cannot be saved without any. Define them first: {path}", path=res_plan._where(res_plan.DEFINE))


def _plain(value: float | None, *, thousands: bool = False) -> str:
    """Un número como se teclea: sin decimales si es entero y con coma en español; vacío si no hay. Con ``thousands`` (una magnitud grande, toneladas o m³: la producción y el objetivo de un periodo;
    T57, H3-7, UI-07), con el separador de miles de su idioma («100 000», que el mismo campo admite al leerlo), como lo escribe el panel."""
    if value is None:
        return ""
    if thousands:
        text = repr(float(value))
        decimals = 0 if float(value).is_integer() else min(len(text.partition(".")[2]), 6)
        return i18n.format_number(float(value), decimals)
    text = str(int(value)) if float(value).is_integer() else repr(float(value))
    return text.replace(".", ",") if i18n.language() == "es" else text


def _text_of(error: BaseException) -> str:
    """El texto de un error para la persona: un valor fuera de su rango nombra **la cifra** (su nombre, no su clave: UI-08) y su rango (UI-09); lo demás, el de siempre."""
    if isinstance(error, ParamError) and i18n.language() == "es" and error.key:
        return render_param(error.code, language="es", **{**error.values, "key": plan_panels.label_of(error.key)})
    return error_text(error)


def _find(items: Any, code: str) -> Any:
    """El elemento de ``items`` de código ``code``; :class:`PlanFormError` si ya no está (otro lo quitó: se vuelve a abrir la lista)."""
    found = next((item for item in items if item.code == code), None)
    if found is None:
        raise PlanFormError(tr("That element is no longer in the plan: open the list again"))
    return found


class _PlanEdit(res_plan._Stateful):
    """Lo común de los diálogos del panel «Plan de avances» (sin base: NOM-01): su estado (``poll`` y descripción con el motivo, el de «Plan de avances…»), el plan que se edita (el elegido en el panel,
    leído de lo guardado en la versión activa), la declaración de lo escrito (el origen del panel), el guardado con ``res.edit_plan`` y lo que sigue (Ctrl+Z, los indicadores y el panel)."""

    COMMAND = STAGES

    @classmethod
    def description(cls, context: Any, properties: Any) -> str:
        """Su descripción (la del catálogo) y, desactivada, el motivo en otra línea."""
        about = described(context, cls.bl_idname, (cls.__doc__ or "").strip())  # type: ignore[attr-defined]
        reason = res_plan.reason_of(STAGES)
        return about if not reason or reason in about else with_note(about, reason)

    # --- El proyecto y el plan ---------------------------------------------------------------

    def _preflight(self, context: Any) -> tuple[Any, Any] | None:
        """Lo que hay antes de abrir o ejecutar un diálogo: sin motivo para no poder (solo lectura, versión no editable) y con la versión activa (sin ella, desde la interfaz, abre la ventana que pide
        una). ``(proyecto, versión)`` o ``None`` si no se puede (ya dicho)."""
        blocked = res_plan.reason_of(STAGES)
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

    def _plan(self, project: Any, version: Any) -> Plan:
        """El plan elegido en el panel, leído de lo guardado en la versión activa; :class:`PlanFormError` si no hay ninguno (con qué hacer)."""
        from ...reserves import plan_store  # al usarlo: habilitar no lo carga (T52)
        shown = plan_panels.plan_view()
        code = "" if shown is None else str(shown.plan_code)
        found = plan_store.read_plan(project, code, version=version.uid) if code else None
        if found is None:
            raise PlanFormError(tr("Choose or create an advances plan first: «New plan…» in the panel"))
        return found

    def _declaration(self, project: Any, version: Any) -> plan_store.Declaration:
        """La declaración de lo que se escribe (UI-29: un solo sitio, el origen del panel): el tipo —HIPÓTESIS por defecto, UI-21—, la fuente, quién decide (por defecto, quien escribe), el motivo y la versión
        activa (RF-009-24)."""
        from ...reserves import plan_store  # al usarlo: habilitar no lo carga (T52)
        shown = plan_panels.plan_view()
        decided = (shown.origin_by.strip() if shown is not None else "") or project.session.user_host
        source = shown.origin_source.strip() if shown is not None else ""
        kind = "ADOPTADO" if shown is not None and shown.origin_kind == "ADOPTED" else "HIPÓTESIS"
        reason = (shown.origin_reason.strip() if shown is not None else "") or tr("Declared in the advances plan panel")
        return plan_store.Declaration(source=source or decided, decided_by=decided, reason=reason, source_kind="person", kind=kind, version=version.code)

    def _origin_text(self) -> str:
        """Lo que dice cada diálogo del origen con que se escribe lo que contiene (una línea: UI-03, UI-09)."""
        shown = plan_panels.plan_view()
        kind = tr("adopted") if shown is not None and shown.origin_kind == "ADOPTED" else tr("an assumption")
        who = (shown.origin_by.strip() if shown is not None else "") or (SESSION.project.session.user_host if SESSION.project is not None else "")
        return tr("The values are written as {kind}, decided by {who}: change it in «Origin of the values» of the panel", kind=kind, who=who)

    def _run(self, context: Any, build: Callable[[Plan], tuple[Plan, str]]) -> set[str]:
        """Lo que hace «Guardar» de cada diálogo: ``build`` arma el plan nuevo y lo que se dirá desde el guardado (:class:`PlanFormError` si lo escrito no vale) y el dominio lo guarda con ``res.edit_plan``.
        Lo que no vale se dice con su objeto, su campo, su valor y la salida y **no se escribe nada** (UI-09)."""
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        project, version = ready
        try:
            plan = self._plan(project, version)
            new, said = build(plan)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            return self._fail(exc)
        return self._save(context, project, version, new, said)

    def _save(self, context: Any, project: Any, version: Any, plan: Plan, said: str) -> set[str]:
        from ...reserves import plan_store  # al usarlo: habilitar no lo carga (T52)
        interactive = getattr(context, "window", None) is not None
        if ensure_ready(res_provenance.EDIT_PLAN, [], report=self.report, dialog=interactive, version=version.uid) is None:  # type: ignore[attr-defined]
            return {"CANCELLED"}
        try:
            edited = plan_store.edit_plan(project, plan, self._declaration(project, version))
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
        undo_watch.record(UndoKind.OPERATION, res_provenance.EDIT_PLAN)
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()
        try:
            plan_panels.refresh_plan(project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudo volver a leer el plan de avances", exc_info=True)
        self.report({"INFO"}, said)  # type: ignore[attr-defined]

    def _dialog(self, context: Any, *, confirm: str | None = None) -> set[str]:
        """El diálogo (Intro guarda): su título es el de la orden en el catálogo."""
        title = command_text(catalog().commands[command_idname(self.bl_idname)].label)  # type: ignore[attr-defined]
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=title, confirm_text=confirm or tr("Save"))

    def _fail(self, error: BaseException) -> set[str]:
        self.report({"ERROR"}, _text_of(error))  # type: ignore[attr-defined]
        return {"CANCELLED"}

    def _open(self, context: Any, fill: Callable[[Plan], None]) -> set[str]:
        """``invoke`` de un diálogo de una fila: el estado, la versión, el plan leído (las listas, al día) y lo que pone ``fill``; el diálogo."""
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        project, version = ready
        try:
            plan_panels.refresh_plan(project)
            fill(self._plan(project, version))
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            return self._fail(exc)
        return self._dialog(context)


# --- «Plan de avances…» --------------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_stages(res_plan._Stateful, bpy.types.Operator):
    """Periods, fronts, fills and dumps, production and reclamation of the advances plan"""

    bl_idname = STAGES
    bl_label = "Advances plan…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    COMMAND = STAGES

    def execute(self, context: Any) -> set[str]:
        """Lee los planes del proyecto y, del elegido, sus periodos, frentes, rellenos y cifras en la vista (nada se escribe) y abre/enfoca el panel «Plan de avances» (su ventana, con ``wm.call_panel``; la barra
        N lo tiene siempre). Desde un guion sin ventana, solo la vista. Con motivo para no poder (solo lectura, versión no editable), el ``poll`` lo dice; el panel se ve igual, con sus botones desactivados."""
        try:
            plan_panels.refresh_plan(SESSION.project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, _text_of(exc))
            return {"CANCELLED"}
        if getattr(context, "window", None) is None:
            return {"FINISHED"}
        return _call_panel(plan_panels.PLAN_PANEL)


# --- El nombre de un plan ------------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_plan_plan(_PlanEdit, bpy.types.Operator):
    """Create an advances plan or rename it: its code never changes"""

    bl_idname = EDIT_PLAN
    bl_label = "Advances plan"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    code: StringProperty(name="Advances plan", description="Code of the plan to rename (empty: a new plan)", options=_HIDDEN)  # type: ignore[valid-type]
    name: StringProperty(name="Name", description="Name of the plan: it can change, its code cannot", options=_FIELD)  # type: ignore[valid-type]

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El nombre del plan que se renombra, o «Plan N» si es nuevo (UI-03); el diálogo de un campo."""
        from ...reserves import plan_store  # al usarlo: habilitar no lo carga (T52)
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        project, _version = ready
        try:
            with project.read() as conn:
                stored = plan_store.read_plans(conn)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            return self._fail(exc)
        found = next((item for item in stored if item.code == self.code), None) if self.code else None
        if self.code and found is None:
            self.report({"ERROR"}, tr("«{code}» is no longer in the project: open the list again", code=self.code))
            return {"CANCELLED"}
        if found is not None:
            self.name = found.name
        elif not self.name.strip():
            self.name = f"{tr('Advances plan')} {len(stored) + 1}"
        return self._dialog(context)

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "name", text=tr("Name"), translate=False)

    def execute(self, context: Any) -> set[str]:
        """Crea el plan (con el código que sale de su nombre, que no cambia nunca) o cambia su nombre; el dominio rechaza un nombre vacío o repetido nombrándolo."""
        from ...reserves import plan_store  # al usarlo: habilitar no lo carga (T52)
        from ...reserves.plan_model import Plan  # al usarlo: habilitar no lo carga (T52)
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        project, version = ready
        name = self.name.strip()
        try:
            if not name:
                raise PlanFormError(tr("Write the name of the plan"))
            with project.read() as conn:
                stored = plan_store.read_plans(conn)
            if self.code:
                found = plan_store.read_plan(project, self.code, version=version.uid)
                if found is None:
                    raise PlanFormError(tr("«{code}» is no longer in the project: open the list again", code=self.code))
                plan = found.renamed(name)
                said = tr("Plan renamed to «{name}»", name=name)
            else:
                plan = Plan(constraint_code(name, {item.code for item in stored}, prefix="plan"), name)
                said = tr("Advances plan «{name}» created", name=name)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            return self._fail(exc)
        shown = plan_panels.plan_view()
        if not self.code and shown is not None:
            shown.plan_code = plan.code  # el panel enseña el plan nuevo en cuanto se guarda
        done = self._save(context, project, version, plan, said)
        if done != {"FINISHED"} and not self.code and shown is not None:
            shown.plan_code = ""
        return done


# --- Un periodo ----------------------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_plan_period(_PlanEdit, bpy.types.Operator):
    """Create a period of the advances plan or change it: its name, how it is defined and the share of each front in it"""

    bl_idname = EDIT_PERIOD
    bl_label = "Period"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    code: StringProperty(name="Period", description="Code of the period to change (empty: a new period)", options=_HIDDEN)  # type: ignore[valid-type]
    name: StringProperty(  # type: ignore[valid-type]
        name="Name", description="Name of the period, such as 1-5 or Year 1: it can change, its code cannot", options=_FIELD)
    mode: EnumProperty(  # type: ignore[valid-type]
        name="How it is defined", description="Whether the period is defined by its duration, by its target or is the rest", items=PERIOD_MODE_ITEMS, default=NONE, options=_FIELD)
    value: StringProperty(  # type: ignore[valid-type]
        name="Duration or target", description="The duration in years or the target in tonnes or cubic metres, according to how the period is defined", options=_FIELD)
    shares: CollectionProperty(type=res_props.GEOBLENDER_PG_res_plan_share, options=_FIELD)  # type: ignore[valid-type]

    _magnitude = "t"
    """La magnitud del plan que se edita (la lee ``invoke``): decide si el objetivo se escribe en t o en m³."""

    def _value_label(self) -> str:
        if self.mode == "YEARS":
            return tr("Duration (years)")
        return tr("Target (t)") if self._magnitude == "t" else tr("Target (m³)")

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El periodo que se cambia (su nombre, cómo se define y su reparto por frente) o uno nuevo «Periodo N» (UI-03); los repartos, una fila por frente (los de un periodo nuevo, vacíos: nada se reparte
        por la persona)."""

        def fill(plan: Plan) -> None:
            self._magnitude = plan.effective_magnitude
            old = _find(plan.periods, self.code) if self.code else None
            self.name = old.name if old is not None else f"{tr('Period')} {len(plan.periods) + 1}"
            self.mode = _MODES_BACK[old.mode] if old is not None else NONE
            self.value = "" if old is None else (_plain(old.years) if old.mode == "years" else _plain(old.target(plan.effective_magnitude), thousands=True))
            self.shares.clear()
            for front in plan.fronts:
                row = self.shares.add()
                row.name = front.name
                row.value = _plain(front.shares.get(self.code)) if old is not None else ""

        return self._open(context, fill)

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        box = layout.box()
        box.prop(self, "name", text=tr("Name"), translate=False)
        box.prop(self, "mode", text=tr("How it is defined"), translate=False)
        if self.mode in ("YEARS", "TARGET"):
            box.prop(self, "value", text=self._value_label(), translate=False)
        if len(self.shares):
            shares = layout.box()
            shares.label(text=tr("Share of each front in this period (%): they must add up to 100"), translate=False)
            for row in self.shares:
                shares.prop(row, "value", text=row.name, translate=False)
        plan_panels.draw_text(layout, self._origin_text(), DIALOG_WIDTH)

    def execute(self, context: Any) -> set[str]:
        """Guarda el periodo y el reparto de cada frente en él, **a la vez** (el dominio exige que sumen 100 % por periodo, RF-022-10): el reparto que no suma 100 % se rechaza con el periodo y la suma y no se
        escribe nada."""
        from ...reserves.plan_model import Period  # al usarlo: habilitar no lo carga (T52)

        def build(plan: Plan) -> tuple[Plan, str]:
            name = self.name.strip()
            if not name:
                raise PlanFormError(tr("Write the name of the period"))
            old = _find(plan.periods, self.code) if self.code else None
            mode = _MODES[self.mode]
            self._magnitude = plan.effective_magnitude
            number = typed_number(self.value, self._value_label(), thousands=mode == "target") if mode in ("years", "target") else None  # el objetivo es t o m³: admite «250.000»
            values: dict[str, float | None] = {}
            if mode == "years":
                values["years"] = number
            elif mode == "target":
                values["target_" + plan.effective_magnitude] = number
            code = old.code if old is not None else plan.new_code("period", name)
            new = plan.with_period(Period(code, name, mode, **values))
            typed = {row.name: row.value for row in self.shares}
            fronts = []
            for front in new.fronts:
                shares = dict(front.shares)
                if front.name in typed:
                    share = typed_number(typed[front.name], tr("Share of {front} in {period} (%)", front=front.name, period=name))
                    if share is None:
                        shares.pop(code, None)
                    else:
                        shares[code] = share
                fronts.append(replace(front, shares=shares))
            new = replace(new, fronts=tuple(fronts))
            return new, (tr("Period «{name}» saved", name=name) if old is not None else tr("Period «{name}» added", name=name))

        return self._run(context, build)


# --- Un frente -----------------------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_plan_front(_PlanEdit, bpy.types.Operator):
    """Create a front of the advances plan or change it: its phases, how it advances, its start layer, its bench profile and its final surface"""

    bl_idname = EDIT_FRONT
    bl_label = "Mining front"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    code: StringProperty(name="Mining front", description="Code of the front to change (empty: a new front)", options=_HIDDEN)  # type: ignore[valid-type]
    name: StringProperty(  # type: ignore[valid-type]
        name="Name", description="Name of the front, such as West: it can change, its code cannot", options=_FIELD)
    domain: CollectionProperty(type=res_props.GEOBLENDER_PG_res_plan_pick, options=_FIELD)  # type: ignore[valid-type]
    domain_index: IntProperty(default=0, min=0, options=_HIDDEN)  # type: ignore[valid-type]
    mode: EnumProperty(  # type: ignore[valid-type]
        name="Advance mode", description="Whether the front advances by azimuth or by distance inside the enclosure", items=FRONT_MODE_ITEMS, default=NONE, options=_FIELD)
    azimuth: StringProperty(  # type: ignore[valid-type]
        name="Advance azimuth (°)", description="The direction the excavation moves towards, in degrees clockwise from the grid north, from 0 up to 360 (not included)", options=_FIELD)
    start: EnumProperty(  # type: ignore[valid-type]
        name="Start layer", description="Layer of lines or points of the project where the front starts", items=start_items, options=_FIELD)
    profile: EnumProperty(  # type: ignore[valid-type]
        name="Bench profile", description="Bench profile of the front: height, face, berm and anchor of its benches", items=profile_items, options=_FIELD)
    final: EnumProperty(  # type: ignore[valid-type]
        name="Final surface", description="Final surface of the excavation of the front, in the same grid as the starting surface", items=surface_items, options=_FIELD)
    z_ref: StringProperty(  # type: ignore[valid-type]
        name="Reference elevation (m)", description="Elevation of the crest of the highest bench of the front; empty: it is calculated from the ground of its phases", options=_FIELD)
    show_advanced: BoolProperty(  # type: ignore[valid-type]
        name="Advanced", description="Show or hide the figures that are rarely changed", default=False, options=_HIDDEN)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El frente que se cambia o uno nuevo «Frente N» (UI-03); la lista de fases de la última partición de la versión (lo que ya tiene el frente, marcado; si una fase ya no existe, también se
        enseña) y, en las listas de capas, perfiles y superficies, lo que ya tiene el frente."""

        def fill(plan: Plan) -> None:
            old = _find(plan.fronts, self.code) if self.code else None
            self.name = old.name if old is not None else f"{tr('Mining front')} {len(plan.fronts) + 1}"
            phases = list(plan_panels.choices().phases)
            taken = set(old.domain) if old is not None else set()
            self.domain.clear()
            for phase in [*phases, *(item for item in sorted(taken) if item not in phases)]:
                row = self.domain.add()
                row.name, row.chosen = phase, phase in taken
            self.mode = _FRONT_MODES_BACK[old.mode] if old is not None else NONE
            self.azimuth = "" if old is None else _plain(old.azimuth_deg)
            self.z_ref = "" if old is None else _plain(old.z_ref_m)
            for prop, items, value in (("start", start_items, old.start if old else None), ("profile", profile_items, old.profile if old else None),
                                       ("final", surface_items, old.final if old else None)):
                known = {item[0] for item in items(self, context)}
                setattr(self, prop, value if value in known else NONE)

        return self._open(context, fill)

    def _advanced_shown(self) -> bool:
        """Si el diálogo enseña lo avanzado (la cota de referencia): lo pidió quien lo abrió o ya hay una escrita (no se esconde lo escrito)."""
        return bool(self.show_advanced or self.z_ref.strip())

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        box = layout.box()
        box.prop(self, "name", text=tr("Name"), translate=False)
        shown_code = plan_panels.front_code(self.code, self.name)
        if shown_code and len(shown_code) > MAX_CODE_ON_ROW:  # un código largo, en su propia fila (UI-28: ninguna etiqueta se corta)
            box.label(text=tr("Code: {code}", code=shown_code), translate=False)
            shown_code = ""
        row = box.row()
        row.label(text=tr("Phases of the domain of the front"), translate=False)
        if shown_code:  # el valor que nombra al frente en el campo «frente» de la capa de arranque, que no cambia nunca; en la fila de las fases, para no alargar el diálogo (UI-01; T68, E-3)
            row.label(text=tr("Code: {code}", code=shown_code), translate=False)
        empty = len(self.domain) == 0
        box.template_list(plan_panels.PICKS_LIST, "domain", self, "domain", self, "domain_index", rows=1 if empty else MAX_DOMAIN_ROWS)  # sin fases, una sola fila vacía: el aviso ocupa su sitio (UI-01)
        if empty:  # la lista vacía dice por qué y qué hacer **antes** de «Guardar» (UI-13, A-8)
            plan_panels.draw_text(box, _no_phases_text(), DIALOG_WIDTH, alert=True)
        box.prop(self, "mode", text=tr("Advance mode"), translate=False)
        if self.mode == "AZIMUTH":
            box.prop(self, "azimuth", text=tr("Advance azimuth (°)"), translate=False)
        box.prop(self, "start", text=tr("Start layer"), translate=False)
        lacking = plan_panels.start_warning(str(self.start), plan_panels.front_code(self.code, self.name), self.name) if self.start != NONE else ""
        if lacking:  # antes de calcular (UI-09, UI-13): el valor que busca la capa y los que tiene (T68, E-3)
            plan_panels.draw_text(box, lacking, DIALOG_WIDTH, alert=True)
        box.prop(self, "profile", text=tr("Bench profile"), translate=False)
        if plan_panels.no_profiles():  # la lista vacía dice qué hacer (UI-13; T68, E-1)
            plan_panels.draw_text(box, tr("There are no bench profiles: create them in Design ▸ Bench profiles…"), DIALOG_WIDTH, alert=True)
        box.prop(self, "final", text=tr("Final surface"), translate=False)
        if self.mode == "AZIMUTH":
            plan_panels.draw_text(layout, tr("Azimuth: where the excavation advances, clockwise from the grid north"), DIALOG_WIDTH)  # una sola línea: la fila del código no alarga el diálogo (UI-01)
        shown = self._advanced_shown()
        layout.row().prop(self, "show_advanced", text=tr("Advanced"), icon="TRIA_DOWN" if shown else "TRIA_RIGHT", emboss=False, translate=False)
        if shown:
            layout.box().prop(self, "z_ref", text=tr("Reference elevation (m)"), translate=False)
            plan_panels.draw_text(layout, tr("Reference elevation: calculated from the ground of its phases (you can fix it)"), DIALOG_WIDTH)
        if not self.code:
            plan_panels.draw_text(layout, tr("A new front starts with 100 % of each period if it is the only one and with 0 % if there are others: share the periods in «Edit…» of each period"),
                                  DIALOG_WIDTH)
        plan_panels.draw_text(layout, self._origin_text(), DIALOG_WIDTH)

    def execute(self, context: Any) -> set[str]:
        """Guarda el frente: su dominio (las fases marcadas, ninguna fase en dos frentes: el dominio lo rechaza nombrando los frentes y la fase), su modo y su azimut, su capa de arranque, su perfil, su superficie
        final y su cota de referencia (vacía: se calcula). Un frente nuevo nace con el único reparto que mantiene la suma (100 % si es el único, 0 % si no)."""
        from ...reserves.plan_model import Front  # al usarlo: habilitar no lo carga (T52)

        def build(plan: Plan) -> tuple[Plan, str]:
            name = self.name.strip()
            if not name:
                raise PlanFormError(tr("Write the name of the front"))
            domain = tuple(row.name for row in self.domain if row.chosen)
            if not domain:
                raise PlanFormError(_no_phases_text() if len(self.domain) == 0 else tr("Choose at least one phase for the domain of the front"))
            old = _find(plan.fronts, self.code) if self.code else None
            mode = _FRONT_MODES[self.mode]
            azimuth = typed_number(self.azimuth, tr("Advance azimuth (°)")) if mode == "azimuth" else None
            z_ref = typed_number(self.z_ref, tr("Reference elevation (m)"))
            chosen = {prop: (None if getattr(self, prop) == NONE else str(getattr(self, prop))) for prop in ("start", "profile", "final")}
            if old is not None:
                shares = dict(old.shares)
            else:
                shares = {period.code: (100.0 if not plan.fronts else 0.0) for period in plan.periods}
            code = old.code if old is not None else plan.new_code("front", name)
            front = Front(code, name, domain, mode, azimuth, z_ref, chosen["profile"], chosen["final"], chosen["start"], shares)
            return plan.with_front(front), (tr("Front «{name}» saved", name=name) if old is not None else tr("Front «{name}» added", name=name))

        return self._run(context, build)


# --- Un relleno o una escombrera -------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_plan_fill(_PlanEdit, bpy.types.Operator):
    """Declare a fill of the hole or a dump of the advances plan for a period: the surface it leaves at the end of the period"""

    bl_idname = EDIT_FILL
    bl_label = "Fill or dump"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    code: StringProperty(name="Fill or dump", description="Code of the fill or dump to change (empty: a new one)", options=_HIDDEN)  # type: ignore[valid-type]
    name: StringProperty(  # type: ignore[valid-type]
        name="Name", description="Name of the fill or dump, such as Dump 1: it can change, its code cannot", options=_FIELD)
    kind: EnumProperty(  # type: ignore[valid-type]
        name="Class", description="Whether it is the fill of the hole left by the excavation or a dump", items=FILL_KIND_ITEMS, default=NONE, options=_FIELD)
    period: EnumProperty(  # type: ignore[valid-type]
        name="Period", description="Period at the end of which the surface is declared", items=period_items, options=_FIELD)
    surface: EnumProperty(  # type: ignore[valid-type]
        name="Surface", description="The complete shape of the fill or dump at the end of the period, from the active version or from the project; it is not a thickness",
        items=surface_items, options=_FIELD)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El relleno o la escombrera que se cambia o uno nuevo «Relleno N» (UI-03); el periodo y la superficie, de listas con su nombre (UI-04)."""

        def fill(plan: Plan) -> None:
            old = _find(plan.fills, self.code) if self.code else None
            self.name = old.name if old is not None else f"{tr('Hole fill')} {len(plan.fills) + 1}"
            self.kind = ("FILL" if old.kind == "fill" else "DUMP") if old is not None else NONE
            periods = {item[0] for item in period_items(self, context)}
            self.period = old.period if old is not None and old.period in periods else (plan.periods[-1].code if plan.periods else NONE)
            known = {item[0] for item in surface_items(self, context)}
            self.surface = old.surface if old is not None and old.surface in known else NONE

        return self._open(context, fill)

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        box = layout.box()
        box.prop(self, "name", text=tr("Name"), translate=False)
        box.prop(self, "kind", text=tr("Class"), translate=False)
        box.prop(self, "period", text=tr("Period"), translate=False)
        box.prop(self, "surface", text=tr("Surface"), translate=False)
        plan_panels.draw_text(layout, tr("The surface is the complete shape at the end of the period: it is not a thickness"), DIALOG_WIDTH)

    def execute(self, context: Any) -> set[str]:
        """Guarda el relleno o la escombrera: su clase, su periodo y su superficie declarada (el dominio rechaza un periodo que no existe o una superficie sin elegir nombrándolo)."""
        from ...reserves.plan_model import Fill  # al usarlo: habilitar no lo carga (T52)

        def build(plan: Plan) -> tuple[Plan, str]:
            name = self.name.strip()
            if not name:
                raise PlanFormError(tr("Write the name of the fill or dump"))
            if self.kind == NONE:
                raise PlanFormError(tr("Choose the class: a fill of the hole or a dump"))
            if self.period == NONE:
                raise PlanFormError(tr("Choose the period of the fill or dump: the plan has no periods yet"))
            old = _find(plan.fills, self.code) if self.code else None
            code = old.code if old is not None else plan.new_code("fill", name)
            surface = "" if self.surface == NONE else str(self.surface)
            fill = Fill(code, name, _FILL_KINDS[self.kind], str(self.period), surface)
            return plan.with_fill(fill), (tr("«{name}» saved", name=name) if old is not None else tr("«{name}» added to the plan", name=name))

        return self._run(context, build)


# --- La producción y la restauración ----------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_edit_plan_production(_PlanEdit, bpy.types.Operator):
    """Production of the advances plan (start date, magnitude and yearly production) or its restoration (lag, transition angle and turning radius)"""

    bl_idname = EDIT_PRODUCTION
    bl_label = "Production and restoration"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    part: EnumProperty(  # type: ignore[valid-type]
        name="Part", description="Whether the production or the restoration of the plan is edited", items=PART_ITEMS, default="PRODUCTION", options=_HIDDEN)
    start_date: StringProperty(  # type: ignore[valid-type]
        name="Start date", description="Date the plan starts, written YYYY-MM-DD", options=_FIELD)
    magnitude: EnumProperty(  # type: ignore[valid-type]
        name="Magnitude", description="What the production calibrates: tonnes of useful material in situ (the default) or cubic metres", items=MAGNITUDE_ITEMS, default="T", options=_FIELD)
    production: StringProperty(  # type: ignore[valid-type]
        name="Yearly production", description="Production per year in tonnes or cubic metres, according to the magnitude: more than zero", options=_FIELD)
    days: StringProperty(  # type: ignore[valid-type]
        name="Days per year", description="Days of the calculation year for the end dates and the durations; empty: it keeps its value", options=_FIELD)
    tolerance: StringProperty(  # type: ignore[valid-type]
        name="Calibration tolerance (%)", description="Most a period may differ from its target when the advances are calibrated, in per cent; empty: it keeps its value", options=_FIELD)
    lag: StringProperty(  # type: ignore[valid-type]
        name="Restoration lag (m)", description="Distance behind the crest of the front from which the excavated ground is restored, in metres: an assumption with no default value",
        options=_FIELD)
    angle: StringProperty(  # type: ignore[valid-type]
        name="Transition angle (°)", description="Angle of the transition of the restoration towards the front, from 0 up to 90 (not included): an assumption with no default value",
        options=_FIELD)
    radius: StringProperty(  # type: ignore[valid-type]
        name="Turnaround radius (m)", description="Radius of the curves of the roads, in metres: an assumption with no default value", options=_FIELD)
    show_advanced: BoolProperty(  # type: ignore[valid-type]
        name="Advanced", description="Show or hide the figures that are rarely changed", default=False, options=_HIDDEN)

    _code = ""
    """El código del plan que se edita (para decir lo que se queda por defecto)."""

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Lo que ya tiene el plan (la magnitud, la producción de esa magnitud, las fechas y las cifras de la restauración), para cambiarlo; sin nada, vacío: ninguna cifra se propone (D-5 a D-7: HIPÓTESIS sin valor
        por defecto, salvo la magnitud, el año y la tolerancia, ADOPTADOS «sin confirmar»)."""

        def fill(plan: Plan) -> None:
            self._code = plan.code
            self.start_date = plan.start_date or ""
            self.magnitude = "T" if plan.effective_magnitude == "t" else "M3"
            self.production = _plain(plan.production(), thousands=True)
            self.days = _plain(plan.days_per_year)
            self.tolerance = _plain(plan.tolerance_pct)
            self.lag, self.angle, self.radius = _plain(plan.restore_lag_m), _plain(plan.restore_angle_deg), _plain(plan.turn_radius_m)

        return self._open(context, fill)

    def _advanced_shown(self) -> bool:
        return bool(self.show_advanced or self.days.strip() or self.tolerance.strip())

    def _production_label(self) -> str:
        return tr("Yearly production (t/year)") if self.magnitude == "T" else tr("Yearly production (m³/year)")

    def _default_text(self, param: str) -> str:
        """Lo que se queda si se deja vacío: el valor por defecto con su tipo («365,25 d [ADO] sin confirmar»)."""
        key = plan_key(self._code or "plan", param)
        return tr("Empty: it keeps {value}", value=record_text(None, key))

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        box = layout.box()
        if self.part == "PRODUCTION":
            box.prop(self, "start_date", text=tr("Start date"), translate=False)
            box.prop(self, "magnitude", text=tr("Magnitude"), translate=False)
            box.prop(self, "production", text=self._production_label(), translate=False)
            shown = self._advanced_shown()
            layout.row().prop(self, "show_advanced", text=tr("Advanced"), icon="TRIA_DOWN" if shown else "TRIA_RIGHT", emboss=False, translate=False)
            if shown:
                more = layout.box()
                more.prop(self, "days", text=tr("Days per year"), translate=False)
                plan_panels.draw_text(more, self._default_text("days_per_year"), DIALOG_WIDTH)
                more.prop(self, "tolerance", text=tr("Calibration tolerance (%)"), translate=False)
                plan_panels.draw_text(more, self._default_text("tolerance_pct"), DIALOG_WIDTH)
        else:
            box.prop(self, "lag", text=tr("Restoration lag (m)"), translate=False)
            box.prop(self, "angle", text=tr("Transition angle (°)"), translate=False)
            box.prop(self, "radius", text=tr("Turnaround radius (m)"), translate=False)
        plan_panels.draw_text(layout, self._origin_text(), DIALOG_WIDTH)

    def execute(self, context: Any) -> set[str]:
        """Guarda la producción (la fecha, la magnitud y la producción de esa magnitud; la de la otra se vacía) o la restauración (el retraso, el ángulo y el radio); el año y la tolerancia, si se escriben. La
        magnitud ``t`` y el año y la tolerancia por defecto no se escriben si no se cambian (siguen ADOPTADOS «sin confirmar», D-5, D-19). El dominio rechaza lo que está fuera de su rango con la cifra y su rango."""

        def build(plan: Plan) -> tuple[Plan, str]:
            if self.part == "RESTORATION":
                lag = typed_number(self.lag, tr("Restoration lag (m)"))
                angle = typed_number(self.angle, tr("Transition angle (°)"))
                radius = typed_number(self.radius, tr("Turnaround radius (m)"))
                return replace(plan, restore_lag_m=lag, restore_angle_deg=angle, turn_radius_m=radius), tr("Restoration of «{name}» saved", name=plan.shown)
            magnitude = "t" if self.magnitude == "T" else "m3"
            number = typed_number(self.production, self._production_label(), thousands=True)  # t o m³ al año: admite «250.000» (T53)
            days = typed_number(self.days, tr("Days per year"))
            tolerance = typed_number(self.tolerance, tr("Calibration tolerance (%)"))
            declared = magnitude if plan.magnitude is not None or magnitude != plan.effective_magnitude else None  # la magnitud por defecto no se escribe: sigue ADOPTADA «sin confirmar»
            return (replace(plan, start_date=self.start_date.strip() or None, magnitude=declared, production_t=number if magnitude == "t" else None,
                            production_m3=number if magnitude == "m3" else None, days_per_year=days if days is not None else plan.days_per_year,
                            tolerance_pct=tolerance if tolerance is not None else plan.tolerance_pct), tr("Production of «{name}» saved", name=plan.shown))

        return self._run(context, build)


# --- Quitar --------------------------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_remove_plan_item(_PlanEdit, bpy.types.Operator):
    """Remove a plan, a period, a front, a fill or a dump from the advances plan (it cannot be undone with Ctrl+Z)"""

    bl_idname = REMOVE_ITEM
    bl_label = "Remove from the plan"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    kind: EnumProperty(  # type: ignore[valid-type]
        name="Kind", description="What is removed: a plan, a period, a front, or a fill or dump", items=REMOVE_ITEMS, default="PERIOD", options=_HIDDEN)
    code: StringProperty(name="Element", description="Code of what is removed", options=_HIDDEN)  # type: ignore[valid-type]

    def _name(self, project: Any, version: Any) -> str:
        """El nombre de lo que se quita (el que le dio la persona); :class:`PlanFormError` si ya no está."""
        from ...reserves import plan_store  # al usarlo: habilitar no lo carga (T52)
        if self.kind == "PLAN":
            with project.read() as conn:
                found = next((item for item in plan_store.read_plans(conn) if item.code == self.code), None)
            if found is None:
                raise PlanFormError(tr("«{code}» is no longer in the project: open the list again", code=self.code))
            return found.name
        plan = self._plan(project, version)
        items = {"PERIOD": plan.periods, "FRONT": plan.fronts, "FILL": plan.fills}[self.kind]
        return str(_find(items, self.code).name)

    def _message(self, name: str) -> str:
        if self.kind == "PLAN":
            return tr("Remove the plan «{name}»? Its periods, fronts, fills and dumps are deleted and its values keep their history in the parameters. It cannot be undone with Ctrl+Z", name=name)
        if self.kind == "PERIOD":
            return tr("Remove the period «{name}»? Its shares and the fills and dumps declared for it go with it. It cannot be undone with Ctrl+Z", name=name)
        if self.kind == "FRONT":
            return tr("Remove the front «{name}»? Its shares go with it, so the other fronts must still add up to 100 % in each period. It cannot be undone with Ctrl+Z", name=name)
        return tr("Remove «{name}» from the plan? It cannot be undone with Ctrl+Z", name=name)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """La confirmación, que dice **lo que se pierde** (UI-15: lo que no se puede deshacer, se dice): nada se escribe hasta confirmarla."""
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        try:
            name = self._name(*ready)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            return self._fail(exc)
        return context.window_manager.invoke_confirm(self, event, title=tr("Remove from the plan"), message=self._message(name), confirm_text=tr("Remove"), translate=False)

    def execute(self, context: Any) -> set[str]:
        """Quita lo pedido con ``res.edit_plan``: de un plan, sus filas (sus parámetros conservan su historial); de un periodo, sus repartos y sus rellenos; de un frente, sus repartos (los demás frentes han de seguir
        sumando 100 % en cada periodo: si no, el dominio lo rechaza con el periodo y la suma y no se escribe nada)."""
        from ...reserves import plan_store  # al usarlo: habilitar no lo carga (T52)
        ready = self._preflight(context)
        if ready is None:
            return {"CANCELLED"}
        project, version = ready
        if self.kind == "PLAN":
            try:
                name = self._name(project, version)
                edited = plan_store.delete_plan(project, self.code)
            except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
                return self._fail(exc)
            shown = plan_panels.plan_view()
            if shown is not None and shown.plan_code == self.code:
                shown.plan_code = ""
            self._after(project, tr("Plan «{name}» removed", name=name), edited)
            return {"FINISHED"}

        def build(plan: Plan) -> tuple[Plan, str]:
            if self.kind == "PERIOD":
                found = _find(plan.periods, self.code)
                return plan.without_period(self.code), tr("Period «{name}» removed", name=found.shown)
            if self.kind == "FRONT":
                found = _find(plan.fronts, self.code)
                return plan.without_front(self.code), tr("Front «{name}» removed", name=found.shown)
            found = _find(plan.fills, self.code)
            return plan.without_fill(self.code), tr("«{name}» removed from the plan", name=found.shown)

        return self._run(context, build)


classes: tuple[type, ...] = (GEOBLENDER_OT_res_edit_stages, GEOBLENDER_OT_res_edit_plan_plan, GEOBLENDER_OT_res_edit_plan_period, GEOBLENDER_OT_res_edit_plan_front,
                             GEOBLENDER_OT_res_edit_plan_fill, GEOBLENDER_OT_res_edit_plan_production, GEOBLENDER_OT_res_remove_plan_item)
"""Las clases del plan de avances (T42): «Plan de avances…» y los diálogos de sus filas."""
