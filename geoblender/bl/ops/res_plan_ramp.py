# SPDX-License-Identifier: GPL-3.0-or-later
"""«Quitar una rampa de un avance…» (spec 032, T32; HU-032-5; RF-032-21, RF-032-22; RF-015-16; UI-04, UI-09, UI-12, UI-13, UI-16, UI-18, UI-19, UI-20, UI-28, UI-34).

Hasta la T32, quitar una rampa por guía del avance de un plan pedía ir al panel de parámetros y cambiar a mano el valor ``res.plan.{p}.ramps.{f}.{i}`` (los códigos de sus rampas). La orden
(:class:`GEOBLENDER_OT_res_remove_advance_ramp`, en Planificación ▸ Avance y producción, tras «Traer las pistas al avance siguiente…») lo hace por su nombre:

- **el diálogo** enseña **una lista** con las rampas por guía de los avances de los planes del proyecto con los valores de la versión activa («RAMPA · Plan · Frente · Periodo», con los nombres de la
  persona y nunca una clave: UI-04, UI-08; ``reserves.advance_ramps.advance_ramps``), quién lo decide, la fuente y el motivo (vacíos, se toman la persona de la sesión y un motivo que dice qué se quitó)
  y **el resumen de lo que se va a escribir** antes de escribirlo (UI-12, UI-18): solo el valor del plan, sin borrar la definición de la rampa ni su guía (se puede volver a añadir con «Rampa por
  guía…»), y que los avances del plan quedan obsoletos hasta «Recalcular lo obsoleto». El botón dice «Quitar la rampa» (UI-19, UI-20); Cancelar y Esc no escriben nada (UI-16);
- **ejecutarla** pasa las reglas del cambio de un parámetro (``check_parameter_change``), quita la rampa en una transacción (``reserves.advance_ramps.remove_advance_ramp``) y hace lo que sigue a
  cambiar un parámetro, como «Rampa por guía…» al añadirla (``parameter_changed``: los avances del plan, si están creados, quedan obsoletos con esa clave por causa; Ctrl+Z no lo deshace y se dice).

Desactivada, con su motivo (UI-13), sin proyecto, en solo lectura, con la versión no editable o sin ninguna rampa por guía en los avances de la versión (``res_plan.reason_of``).
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass, field
from typing import Any

import bpy
from bpy.props import EnumProperty, StringProperty

from ...core import i18n
from ...core.errors import GeoblenderError
from ...core.i18n import tr
from ...core.params import ParameterStore
from ...core.provenance.undo import UndoKind
from ..scene import undo_watch
from ..scene import versions as scene_versions
from ..ui import plan_panels
from ..ui import provenance as ui_provenance
from ..ui.commands import catalog, command_idname
from ..ui.commands import text as command_text
from . import res_plan
from .core_provenance import SESSION, check_parameter_change, error_text, parameter_changed
from .des import _FIELD, TRANSLATION_CONTEXT

LOGGER = logging.getLogger("geoblender.bl.ops")

REMOVE_RAMP = res_plan.REMOVE_RAMP
DIALOG_WIDTH = res_plan.DIALOG_WIDTH
NONE = "—"
"""La lista sin ninguna rampa (con su porqué)."""
SEP = "|"
"""El separador del identificador de una rampa de la lista: ``plan|frente|periodo|rampa``."""


@dataclass(eq=False)
class _Ramps:
    """Lo leído del proyecto para el diálogo (una lista viva del módulo: Blender no copia lo que devuelve un ``items``) y de qué proyecto, versión e idioma es (``key``)."""

    key: tuple[int, str, str] | None = None
    refs: dict[str, Any] = field(default_factory=dict)
    names: dict[str, str] = field(default_factory=dict)
    items: list[tuple[str, str, str]] = field(default_factory=list)


_RAMPS = _Ramps()


def forget_ramps() -> None:
    """Olvida lo leído (otro proyecto, otra versión, rampas nuevas): la siguiente vez se lee de nuevo."""
    _RAMPS.key = None
    _RAMPS.refs.clear()
    _RAMPS.names.clear()
    _RAMPS.items.clear()


def ident(ref: Any) -> str:
    """El identificador de la rampa ``ref`` (``AdvanceRampRef``) en la lista."""
    return SEP.join((ref.plan, ref.front, ref.period, ref.ramp))


def _ensure_ramps() -> None:
    """Lee las rampas por guía de los avances con los valores de la versión activa y el nombre de cada rampa; solo si cambió el proyecto, la versión o el idioma."""
    from ...design.pit_ramp_def import ramp_names  # al usarlo: habilitar no carga las rampas
    from ...reserves import advance_ramps

    project, version = SESSION.project, scene_versions.active_version() or ""
    key = (id(project), version, i18n.language())
    if _RAMPS.key == key:
        return
    forget_ramps()
    _RAMPS.key = key
    if project is None or not version:
        return
    try:
        with project.read() as conn:
            names = ramp_names(conn)
            refs = advance_ramps.advance_ramps(project, version, conn=conn)
    except (GeoblenderError, sqlite3.Error, OSError, ValueError):
        LOGGER.debug("No se pudieron leer las rampas de los avances de la versión «%s»", version, exc_info=True)
        forget_ramps()
        return
    for ref in refs:
        name = names.get(ref.ramp, ref.ramp)
        _RAMPS.refs[ident(ref)] = ref
        _RAMPS.names[ident(ref)] = name
        _RAMPS.items.append((ident(ref), f"{name} · {ref.advance_name}", tr("The guided ramp «{ramp}» of the advance «{advance}»", ramp=name, advance=ref.advance_name)))


def ramp_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las rampas por guía de los avances de la versión activa («RAMPA · Plan · Frente · Periodo»); sin ninguna, «—» con su porqué."""
    _ensure_ramps()
    return _RAMPS.items if _RAMPS.items else [(NONE, tr("No ramp"), tr("No advance has a guided ramp in this version"))]


class GEOBLENDER_OT_res_remove_advance_ramp(res_plan._Stateful, bpy.types.Operator):
    """Remove a guided ramp from the advance of a plan that has it, without deleting its definition or its guide: the advances of the plan are left out of date until they are recomputed"""

    bl_idname = REMOVE_RAMP
    bl_label = "Remove a ramp from an advance…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    COMMAND = REMOVE_RAMP

    ramp: EnumProperty(  # type: ignore[valid-type]
        name="Guided ramp of an advance", description="Guided ramp to remove and the advance that has it (plan, front and period)", items=ramp_items, options=_FIELD)
    decided_by: StringProperty(  # type: ignore[valid-type]
        name="Decided by", description="Who decides to remove the ramp (empty: the person of the session)", options=_FIELD)
    source: StringProperty(  # type: ignore[valid-type]
        name="Source", description="Document, standard, person, operation or algorithm the change comes from (empty: the decider)", options=_FIELD)
    reason: StringProperty(  # type: ignore[valid-type]
        name="Reason", description="Why the ramp is removed from the advance (recorded in the history of the value; empty: which ramp was removed)", options=_FIELD)

    # --- El diálogo -----------------------------------------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El diálogo con la lista de las rampas de los avances (la primera elegida) y el resumen de lo que se escribirá; con motivo para no poder, lo dice y no abre nada."""
        blocked = res_plan.reason_of(self.COMMAND)
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        forget_ramps()
        _ensure_ramps()
        if not _RAMPS.items:
            self.report({"ERROR"}, tr("No advance has a guided ramp in this version"))
            return {"CANCELLED"}
        if str(self.ramp) not in _RAMPS.refs:
            self.ramp = _RAMPS.items[0][0]
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(self.COMMAND)].label),
                                                          confirm_text=tr("Remove the ramp"))

    def summary(self) -> tuple[str, ...]:
        """Lo que se va a escribir (UI-18), antes de escribirlo: la rampa y el avance, lo que no se borra y lo que queda obsoleto."""
        ref = _RAMPS.refs.get(str(self.ramp))
        if ref is None:
            return (tr("No advance has a guided ramp in this version"),)
        name = _RAMPS.names.get(str(self.ramp), ref.ramp)
        return (tr("The guided ramp «{ramp}» is removed from the advance «{advance}»: only the value of the plan changes.", ramp=name, advance=ref.advance_name),
                tr("Its definition and its guide are not deleted: it can be added again with «Guided ramp…»."),
                tr("The advances of the plan «{plan}» are left out of date until «Recompute the stale results», which calculates them without it. Ctrl+Z does not undo it.", plan=ref.plan_name))

    def draw(self, context: Any) -> None:
        """La lista de las rampas, quién lo decide (plegable en la misma caja) y el resumen de lo que se escribirá (nada se escribe hasta «Quitar la rampa»)."""
        layout = self.layout
        layout.use_property_split = True
        box = layout.box()
        box.prop(self, "ramp", text=tr("Guided ramp of an advance"), translate=False)
        record = layout.box()
        record.prop(self, "decided_by", text=tr("Decided by"), translate=False)
        record.prop(self, "source", text=tr("Source"), translate=False)
        record.prop(self, "reason", text=tr("Reason"), translate=False)
        for line in self.summary():
            plan_panels.draw_text(layout, line, DIALOG_WIDTH)

    # --- Ejecutarla ------------------------------------------------------------------------------------------------------------

    def execute(self, context: Any) -> set[str]:
        """Quita la rampa elegida de su avance (véase el módulo) y dice lo que hizo; con motivo para no poder o si la rampa ya no es de ese avance, lo dice sin escribir nada."""
        from ...reserves import advance_ramps

        blocked = res_plan.reason_of(self.COMMAND)
        if blocked:
            self.report({"ERROR"}, blocked)
            return {"CANCELLED"}
        _ensure_ramps()
        ref = _RAMPS.refs.get(str(self.ramp))
        project, version = SESSION.project, scene_versions.active_version()
        if ref is None or project is None or not version:
            self.report({"ERROR"}, tr("Choose the guided ramp of an advance to remove"))
            return {"CANCELLED"}
        name = _RAMPS.names.get(str(self.ramp), ref.ramp)
        who = str(self.decided_by).strip() or str(project.session.user_host)
        source = str(self.source).strip() or who
        reason = str(self.reason).strip() or tr("Guided ramp «{ramp}» removed from the advance «{advance}»", ramp=name, advance=ref.advance_name)
        try:
            with project.read() as conn:
                record = ParameterStore(project).get(ref.key, version=version, conn=conn)
            held = [code for code in res_plan_codes(None if record is None else record.value) if code != ref.ramp]
            check_parameter_change(project, ref.key, ", ".join(held) or None, version)
            advance_ramps.remove_advance_ramp(project, ref, version_uid=version, source=source, decided_by=who, reason=reason)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
            forget_ramps()
            return {"CANCELLED"}
        undo_watch.record(UndoKind.PARAMETER, ref.key)  # Ctrl+Z no lo deshace
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()
        parameter_changed(project, ref.key, version)
        forget_ramps()
        self.report({"INFO"}, tr("The guided ramp «{ramp}» is removed from the advance «{advance}»: its advances are out of date until «Recompute the stale results»", ramp=name,
                                 advance=ref.advance_name))
        return {"FINISHED"}


def res_plan_codes(value: object) -> tuple[str, ...]:
    """Los códigos de las rampas de un avance de su valor (``reserves.plan_model.ramp_codes``)."""
    from ...reserves.plan_model import ramp_codes  # al usarlo: habilitar no carga los avances

    return ramp_codes(value)


classes: tuple[type, ...] = (GEOBLENDER_OT_res_remove_advance_ramp,)
