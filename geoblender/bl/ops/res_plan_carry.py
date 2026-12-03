# SPDX-License-Identifier: GPL-3.0-or-later
"""«Traer las pistas al avance siguiente…» (spec 022, T65; HU-022-3; RF-022-31, RF-022-17, RF-022-28, RF-022-29; D-20; DIFF-022c; plan 022 S-5; UI-01, UI-04, UI-09, UI-10, UI-11, UI-12, UI-13, UI-16, UI-18,
UI-19, UI-24).

La orden (:class:`GEOBLENDER_OT_res_carry_roads`; modelo: «Volver a pedir las toneladas…» y «Traer las entidades de…» de la 015) **recrea**, dentro de la versión activa, las pistas de la 017 que parten del
MDT de un avance sobre el MDT del avance siguiente del mismo plan:

- **el diálogo** (UI-18, UI-12) pide **un plan y un periodo de listas** con el nombre de la persona (UI-04: los planes con avances creados en la versión y los periodos que tienen un siguiente) y enseña **una
  casilla por pista** (las que parten del MDT del periodo y sus ramales, marcadas) y **el resumen de lo que se va a escribir, antes de escribirlo**: las pistas nuevas con su nombre y el MDT del avance siguiente
  por el suyo (nunca una clave), que son copia de la definición sin resultados y que las originales no cambian, que se calculan a continuación en orden con las reglas de las pistas y **cuánto tarda cada
  una** (UI-24), **lo que quedará obsoleto** (la pista nueva, con el MDT por causa, al recalcular el avance siguiente; ahora, nada) y lo que no se traerá y por qué (la superficie siguiente que ya ocupa otra
  entidad, lo que la pista apoyaba). El botón dice «Traer y calcular» (UI-19);
- **ejecutarla** crea las definiciones con ``design.road_carry.carry_roads`` (una transacción: nada a medias) y calcula las pistas nuevas con ``road_carry.carry_calculate_steps`` **por pasos con el avance en la
  barra de estado y Esc** (cada llamada ≤ 0,05 s; RNF-022-05); desde un guion, de una vez. **Esc deja completas las ya calculadas y sin calcular las demás, y lo dice** con cómo calcularlas (UI-16, UI-11:
  ni temporizador ni texto en la barra de estado); la pista que no cabe en el MDT siguiente **queda sin calcular con su causa** y lo que parte de ella también; al terminar, un aviso por cada una;
- nada se hace si la superficie siguiente ya es la partida de otra entidad (RF-015-04): no escribe y dice cuál la ocupa; el **último periodo** del plan y un plan sin avances en la versión se rechazan nombrando
  el plan y el periodo (``reserves.advance_carry``), sin escribir;
- **las rampas por guía** del frente en ese avance (spec 032, T21; RF-032-22; RF-022-31 con la DIFF-022j): el diálogo enseña también una casilla por cada una (marcadas) y lo que se hará con
  ellas; ejecutar las trae al mismo frente del avance siguiente con ``design.road_carry.carry_ramps`` (una definición nueva con su guía copiada en una capa suya y sus valores, en una
  transacción) **antes** que las pistas, y el plan queda obsoleto hasta «Recalcular lo obsoleto», que las calcula sobre el avance siguiente. Lo que se trae se mira entero antes de escribir
  nada (``plan_ramp_carry`` y ``plan_carry``).

**Las capas**: ``bl`` → ``reserves`` (el par de MDT, que nombra la 022) → ``design`` (la copia y el cálculo, que no saben de planes): ``reserves`` no importa más de ``design`` por esto (S-5). Desactivada, con su
motivo (UI-13), con el proyecto en solo lectura, con la versión no editable o sin avances creados en ella (``res_plan.reason_of``, RF-022-28).
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass, field
from typing import Any

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty

from ...core import i18n
from ...core.errors import GeoblenderError
from ...core.i18n import tr
from ...core.project.model import Progress
from ...core.provenance.undo import UndoKind
from ...design import provenance as des_provenance
from ..props.des import GEOBLENDER_PG_des_bring_row
from ..scene import project_session, undo_watch
from ..scene import versions as scene_versions
from ..ui import plan_panels
from ..ui import provenance as ui_provenance
from ..ui.commands import catalog, command_idname
from ..ui.commands import text as command_text
from . import res_plan
from .core import _StepsModal
from .core_provenance import SESSION, ProvenanceAwareOperator, error_text
from .des import _FIELD, _HIDDEN, TRANSLATION_CONTEXT
from .res_plan_advances import NONE, _CHOICES, _ensure, forget_choices

LOGGER = logging.getLogger("geoblender.bl.ops")

CARRY = res_plan.CARRY
DIALOG_WIDTH = res_plan.DIALOG_WIDTH
UNDO_TYPE = des_provenance.ROAD
"""Lo que apunta Ctrl+Z (no deshace lo escrito en el proyecto): las pistas son operaciones ``des.road``."""
NOTICES_SHOWN = frozenset({"des.carry_with_predecessor", "des.carry_start_taken", "des.carry_depends_on_skipped", "des.entity_bring_supports_lost"})
"""Los avisos de ``design.road_carry`` que el resumen del diálogo enseña antes de escribir."""
SECONDS_PER_2M_CELLS = 15
"""Lo que tarda como mucho una pista por cada 2 millones de celdas de su ventana de cálculo (s): el presupuesto de RNF-017-04 (disco local), que el diálogo dice antes de empezar (UI-24)."""


# --- Las listas: planes con avances creados y sus periodos con siguiente (UI-04) ------------------------------------------------------


@dataclass(eq=False)
class _Carry:
    """Lo leído del proyecto para el diálogo (listas vivas del módulo: Blender no copia lo que devuelve un ``items``) y de qué proyecto, versión e idioma es (``key``)."""

    key: tuple[int, str, str] | None = None
    pairs: dict[str, tuple[Any, ...]] = field(default_factory=dict)
    periods: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)
    plans: list[tuple[str, str, str]] = field(default_factory=list)
    summaries: dict[tuple[str, str, tuple[str, ...]], tuple[str, ...]] = field(default_factory=dict)


_CARRY = _Carry()


def forget_carry() -> None:
    """Olvida lo leído (otro proyecto, otra versión, avances o pistas nuevas): la siguiente vez se lee de nuevo."""
    _CARRY.key = None
    _CARRY.pairs.clear()
    _CARRY.periods.clear()
    _CARRY.plans.clear()
    _CARRY.summaries.clear()


def _ensure_carry() -> None:
    """Lee los planes con avances creados en la versión activa y, de cada uno, el par de cada periodo que tiene un siguiente (``reserves.advance_carry``); solo si cambió el proyecto, la versión o el idioma."""
    from ...reserves import advance_carry  # al usarlo: habilitar no carga el cálculo

    project, version = SESSION.project, scene_versions.active_version() or ""
    key = (id(project), version, i18n.language())
    if _CARRY.key == key:
        return
    forget_carry()
    _CARRY.key = key
    if project is None or not version:
        return
    try:
        for plan in advance_carry.advance_plans(project, version):
            pairs = advance_carry.pairs_of(plan)
            _CARRY.pairs[plan.code] = pairs
            _CARRY.periods[plan.code] = [(item.period, f"{item.period_name} → {item.next_name}", tr("Bring the roads that leave the MDT of this period to the MDT of the next one"))
                                         for item in pairs]
    except (GeoblenderError, sqlite3.Error, OSError, ValueError):
        LOGGER.debug("No se pudieron leer los planes con avances de la versión «%s»", version, exc_info=True)
        forget_carry()


def plan_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los planes con avances creados en la versión activa (los de «Volver a pedir las toneladas…»), con el nombre de la persona."""
    _ensure()
    _ensure_carry()
    found = [item for item in _CHOICES.exportable if _CARRY.periods.get(item[0])]
    _CARRY.plans[:] = found if found else list(_CHOICES.exportable)  # una lista viva del módulo: Blender no copia lo que devuelve un ``items``
    return _CARRY.plans


def period_items(self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los periodos del plan elegido que tienen un siguiente («A1 → A2»); sin ninguno, «—» con su porqué."""
    _ensure_carry()
    found = _CARRY.periods.get(str(getattr(self, "plan", "")))
    return found if found else [(NONE, tr("No period"), tr("The plan has no period with a next one"))]


def brought_type() -> str:
    """Lo que apunta Ctrl+Z al traer rampas por guía (spec 032, T21): la operación de las definiciones de rampa."""
    from ...design import pit_ramp_def  # al usarlo: habilitar no carga las rampas

    return str(pit_ramp_def.EDIT_PIT_RAMPS)


def _surface_names(pair: Any) -> dict[str, str]:
    """Cómo se dicen en los avisos las dos superficies del par: «MDT del avance A2» y no el nombre de su dato (UI-08)."""
    return {pair.source: tr("MDT of the advance {period}", period=pair.period_name), pair.target: tr("MDT of the advance {period}", period=pair.next_name)}


def _pair(plan: str, period: str) -> Any:
    """El par de MDT (``reserves.advance_carry.PeriodPair``) de ese periodo del plan elegido, o ``None``."""
    return next((item for item in _CARRY.pairs.get(plan, ()) if item.period == period), None)


def _load_rows(self: Any) -> None:
    """Pone en ``rows`` las pistas que parten del MDT del periodo elegido y sus ramales (``design.road_carry.candidates``: solo lee) y en ``ramp_rows`` (spec 032, T21) las rampas por guía
    de los frentes en ese periodo (``road_carry.ramp_candidates``), todas marcadas; sin ninguna, las listas vacías."""
    from ...design import road_carry  # al usarlo: habilitar no carga las entidades

    self.rows.clear()
    ramps = getattr(self, "ramp_rows", None)
    if ramps is not None:
        ramps.clear()
    _ensure_carry()
    pair, project, version = _pair(str(self.plan), str(self.period)), SESSION.project, scene_versions.active_version() or ""
    if pair is None or project is None or not version:
        return
    try:
        found = road_carry.candidates(project, version, pair.source)
        guided = road_carry.ramp_candidates(project, pair.ramps) if ramps is not None else ()
    except (GeoblenderError, sqlite3.Error, OSError, ValueError):
        LOGGER.debug("No se pudieron leer las pistas que parten de «%s»", pair.source, exc_info=True)
        return
    for item in found:
        row = self.rows.add()
        row.name, row.label, row.selected = item.code, item.name, True
    for ramp in guided:
        row = ramps.add()  # type: ignore[union-attr]
        row.name, row.label, row.selected = ramp.code, tr("{ramp} (front «{front}»)", ramp=ramp.name, front=ramp.front_name), True


def _plan_changed(self: Any, _context: Any) -> None:
    """El ``update`` del plan: el primer periodo con siguiente del plan nuevo y sus pistas."""
    _ensure_carry()
    found = _CARRY.periods.get(str(self.plan))
    if found:
        self.period = found[0][0]
    _load_rows(self)


def _period_changed(self: Any, _context: Any) -> None:
    """El ``update`` del periodo: las pistas que parten de su MDT."""
    _load_rows(self)


# --- La orden -------------------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_res_carry_roads(res_plan._Stateful, ProvenanceAwareOperator, _StepsModal, bpy.types.Operator):
    """Bring the roads that leave the MDT of an advance, and their branches, to the MDT of the next advance of the same version and calculate them there, without touching the originals"""

    bl_idname = CARRY
    bl_label = "Bring the roads to the next advance…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    provenance_op_type = des_provenance.ROAD
    COMMAND = CARRY
    STEP_BUDGET_S = 0.05
    """Como las demás órdenes de R-50: cada paso, ≤ 0,05 s (ninguna llamada de más de 0,2 s, RNF-022-05)."""

    plan: EnumProperty(  # type: ignore[valid-type]
        name="Advances plan", description="Advances plan of the active version whose roads are brought to the next advance", items=plan_items, options=_FIELD, update=_plan_changed)
    period: EnumProperty(  # type: ignore[valid-type]
        name="Period the roads leave from", description="Period of the plan whose MDT the roads leave from: they are brought to the MDT of the next period", items=period_items, options=_FIELD,
        update=_period_changed)
    rows: CollectionProperty(type=GEOBLENDER_PG_des_bring_row, options=_FIELD)  # type: ignore[valid-type]
    ramp_rows: CollectionProperty(type=GEOBLENDER_PG_des_bring_row, options=_FIELD)  # type: ignore[valid-type]
    in_steps: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]

    # --- El diálogo -----------------------------------------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El diálogo con el plan (el elegido en el panel o el primero con avances) y el primer periodo que tiene siguiente, las pistas que parten de su MDT y el resumen de lo que escribirá; con motivo para no
        poder (sin avances creados, solo lectura, versión no editable…), lo dice y no abre nada."""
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
            forget_carry()
            _ensure()
            _ensure_carry()
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        codes = [item[0] for item in plan_items(None, None) if _CARRY.periods.get(item[0])]
        if not codes:
            self.report({"ERROR"}, tr("None of the plans with advances in this version has a period with a next one: there is no advance to bring the roads to"))
            return {"CANCELLED"}
        shown = plan_panels.plan_view()
        chosen = str(getattr(shown, "plan_code", "")) if shown is not None else ""
        if not self.properties.is_property_set("plan") or self.plan not in codes:
            self.plan = chosen if chosen in codes else codes[0]
        found = _CARRY.periods.get(str(self.plan), [])
        if found and str(self.period) not in {item[0] for item in found}:
            self.period = found[0][0]
        _load_rows(self)
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(self.COMMAND)].label),
                                                          confirm_text=tr("Bring and calculate"))

    def _chosen(self) -> list[str] | None:
        """Las pistas marcadas (``None``: todas, o no hay lista); la lista vacía si no hay ninguna marcada."""
        if len(self.rows) == 0:
            return None
        chosen = [row.name for row in self.rows if row.selected]
        return None if len(chosen) == len(self.rows) else chosen

    def _ramp_list(self) -> Any:
        return getattr(self, "ramp_rows", None) or ()

    def _chosen_ramps(self) -> list[str]:
        """Las rampas por guía marcadas (spec 032, T21), por su código; ninguna si no hay o no se marcó ninguna."""
        return [row.name for row in self._ramp_list() if row.selected]

    def _ramps_summary(self, pair: Any, project: Any, version: str) -> list[str]:
        """Lo que se hará con las rampas por guía marcadas (spec 032, T21; UI-18), dicho antes de escribirlo (``road_carry.plan_ramp_carry``: solo lee)."""
        from ...design import road_carry  # al usarlo: habilitar no carga las entidades

        chosen = self._chosen_ramps()
        if not chosen:
            return []
        try:
            found = road_carry.plan_ramp_carry(project, version, pair.ramps, codes=chosen, label=pair.next_name, source_label=pair.period_name)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            return [error_text(exc)]
        names = ", ".join(f"«{item.name}»" for item in found.ramps)
        return [tr("New guided ramps in the same front of the advance «{next}»: {names}. They copy the values of the originals and their guide, in a new layer of their own named after "
                   "the new ramp, which you can move in QGIS without touching the original; the originals do not change.", next=pair.next_name, names=names),
                tr("The plan of advances becomes out of date: «Recompute the stale results» inserts them on the face of «{next}». Each copied guide is first moved toward the rock up "
                   "to that face, with the surfaces of the last calculation of the plan.", next=pair.next_name)]

    def _summary(self) -> tuple[str, ...]:
        """Lo que escribirá la orden, **dicho antes de escribirlo** (UI-18; ``design.road_carry.plan_carry``: solo lee), en el idioma de Geoblender y con los nombres de la persona."""
        from ...design import road_carry  # al usarlo: habilitar no carga las entidades

        pair, project, version = _pair(str(self.plan), str(self.period)), SESSION.project, scene_versions.active_version() or ""
        chosen = self._chosen()
        if pair is None or project is None or not version:
            return ()
        ramps = self._chosen_ramps()
        key = (str(self.plan), str(self.period), tuple(chosen) if chosen is not None else ("*",), tuple(ramps))
        if key in _CARRY.summaries:
            return _CARRY.summaries[key]
        no_roads = len(self.rows) == 0 or (chosen is not None and not chosen)
        if no_roads and not ramps:
            return (tr("Choose at least one road to bring") if len(self._ramp_list()) == 0 else tr("Choose at least one road or guided ramp to bring"),)
        lines: list[str] = []
        if not no_roads:
            try:
                found = road_carry.plan_carry(project, version, pair.source, pair.target, codes=chosen, label=pair.next_name, surface_names=_surface_names(pair),
                                              source_label=pair.period_name)
            except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
                return (error_text(exc),)
            shown = i18n.language()
            lines = [notice.text(shown) for notice in found.notices if notice.code in NOTICES_SHOWN]
        if not no_roads and found.carried:
            names = ", ".join(f"«{item.name}»" for item in found.carried)
            lines.append(tr("New roads on the MDT of «{next}»: {names}. They are copies of the definition of the originals, without their results; the originals do not change.",
                            next=pair.next_name, names=names))
            lines.append(tr("They are calculated next, in order, with the rules of the roads; one that does not fit on that MDT is left uncalculated with its cause. Esc cancels: the ones already "
                            "calculated stay."))
            lines.append(tr("Each road takes up to about {seconds} s per 2 million cells of its calculation window.", seconds=SECONDS_PER_2M_CELLS))
            lines.append(tr("The new roads will be out of date, with the MDT as the cause, when the advance «{next}» is recalculated; nothing becomes out of date now.", next=pair.next_name))
        lines += self._ramps_summary(pair, project, version)
        _CARRY.summaries[key] = tuple(lines)
        return _CARRY.summaries[key]

    def draw(self, context: Any) -> None:
        """El plan y el periodo (dos listas), una casilla por pista y por rampa por guía (spec 032, T21) y el resumen de lo que se va a escribir (UI-18): nada se escribe hasta «Traer y
        calcular»."""
        layout = self.layout
        layout.use_property_split = True
        box = layout.box()
        box.prop(self, "plan", text=tr("Advances plan"), translate=False)
        box.prop(self, "period", text=tr("Period the roads leave from"), translate=False)
        pair = _pair(str(self.plan), str(self.period))
        ramps = self._ramp_list()
        if len(self.rows) == 0 and len(ramps) == 0:
            plan_panels.draw_text(layout, tr("No road leaves the MDT of «{period}»: there is nothing to bring. Create one first: {path}", period=pair.period_name if pair is not None else str(self.period),
                                                     path=res_plan._where(des_provenance.ROAD_COMMAND)), DIALOG_WIDTH)
            return
        if len(self.rows) > 0:
            layout.label(text=tr("Roads to bring (the ones that leave its MDT and their branches):"), translate=False)
            picks = layout.box()
            for row in self.rows:
                picks.prop(row, "selected", text=row.label, translate=False)
        if len(ramps) > 0:
            layout.label(text=tr("Guided ramps to bring (the ones of its fronts in that advance):"), translate=False)
            picks = layout.box()
            for row in ramps:
                picks.prop(row, "selected", text=row.label, translate=False)
        for line in self._summary():
            plan_panels.draw_text(layout, line, DIALOG_WIDTH)

    # --- Ejecutarla ------------------------------------------------------------------------------------------------------------

    def _error_text(self, exc: BaseException) -> str:
        return error_text(exc)

    def execute(self, context: Any) -> set[str]:
        """Crea las pistas nuevas en la versión activa (``design.road_carry.carry_roads``: las definiciones, en una transacción) y las **calcula** en orden (``carry_calculate_steps``): desde la interfaz,
        **por pasos con el avance en la barra de estado y Esc**; desde un guion, de una vez. Sin nada que traer (la superficie siguiente ya ocupada, el último periodo, un plan sin avances…), lo dice y no
        escribe nada. Antes, las rampas por guía marcadas (spec 032, T21) se traen al mismo frente del avance siguiente (``road_carry.carry_ramps``, una transacción), tras mirar sin escribir que
        las pistas también se pueden traer."""
        refusal = self._version_refusal() or res_plan.reason_of(self.COMMAND) or None
        if refusal is not None:
            self.report({"ERROR"}, refusal)
            return {"CANCELLED"}
        from ...design import road_carry  # al usarlo: habilitar no carga las entidades
        from ...reserves import advance_carry  # al usarlo: habilitar no carga el cálculo

        project, version = SESSION.project, scene_versions.active_version() or ""
        try:
            _ensure_carry()
            if str(self.plan) in ("", NONE) or str(self.period) in ("", NONE):
                raise ValueError(tr("Choose the advances plan and the period the roads leave from"))
            pair = advance_carry.carry_pair(project, str(self.plan), str(self.period), version=version)
            chosen = self._chosen()
            ramps = self._chosen_ramps()
            with_roads = not (chosen is not None and not chosen) and not (len(self.rows) == 0 and len(self._ramp_list()) > 0)
            if not with_roads and not ramps:
                raise ValueError(tr("Choose at least one road to bring") if len(self._ramp_list()) == 0 else tr("Choose at least one road or guided ramp to bring"))
            kwargs = {"label": pair.next_name, "source_label": pair.period_name}
            if ramps and with_roads:  # todo mirado antes de escribir nada
                road_carry.plan_carry(project, version, pair.source, pair.target, codes=chosen, surface_names=_surface_names(pair), **kwargs)
            if ramps:  # la guía copiada de cada una, llevada a la cara del avance siguiente (spec 032, T33)
                from ...reserves import advance_carry_guide  # al usarlo: traer sin rampas no prepara el plan

                brought = road_carry.carry_ramps(project, version, pair.ramps, codes=ramps, move=advance_carry_guide.guide_mover(project, version, pair), **kwargs)
            else:
                brought = None
            carried = road_carry.carry_roads(project, version, pair.source, pair.target, codes=chosen, surface_names=_surface_names(pair), **kwargs) if with_roads else None
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        shown = i18n.language()
        for notice in (*(brought.notices if brought is not None else ()), *(carried.notices if carried is not None else ())):
            self._report({"WARNING" if notice.severity == "warning" else "INFO"}, notice.text(shown))
        forget_carry()
        if brought is not None and brought.written:
            undo_watch.record(UndoKind.OPERATION, brought_type())  # Ctrl+Z no deshace lo escrito en el proyecto
            if ui_provenance.refresh(force=True):
                ui_provenance.redraw()
        if carried is None or not carried.written:  # sin pistas que traer (ya está dicho por qué): las rampas, si las había, ya están
            forget_choices()
            return {"FINISHED"} if brought is not None and brought.written else {"CANCELLED"}
        undo_watch.record(UndoKind.OPERATION, UNDO_TYPE)  # Ctrl+Z no deshace lo escrito en el proyecto
        self._project, self._pair_found, self._carried = project, pair, carried
        self._outcome = road_carry.CarryReport(carried.version, expected=tuple(str(item.code) for item in carried.carried))  # las que se esperan, desde el principio: Esc antes del primer paso las nombra (H3-N4)
        steps = road_carry.carry_calculate_steps(project, carried, budget_s=self.STEP_BUDGET_S, report=self._outcome)
        if self.in_steps and getattr(context, "window", None) is not None:
            self._start(context, steps)
            return {"RUNNING_MODAL"}
        found = res_plan._drained(self, steps)
        if found is None:
            self._told_cancelled()
            return {"FINISHED"}  # las definiciones están escritas
        self._finished(found)
        return {"FINISHED"}

    def _names(self, codes: tuple[str, ...]) -> str:
        """Los nombres de las pistas traídas de código ``codes``, entre comillas latinas."""
        by_code = {str(item.code): str(item.name) for item in self._carried.carried}
        return ", ".join(f"«{by_code.get(code, code)}»" for code in codes)

    def _finished(self, report: Any) -> None:
        """Lo que hace la orden al terminar los pasos: los indicadores de la procedencia al día, las listas leídas de nuevo y el informe: cuántas pistas quedaron calculadas, **una advertencia por cada una que
        quedó sin calcular, con su causa** y lo que dejó la cadena de las entidades."""
        if ui_provenance.refresh(force=True):
            ui_provenance.redraw()
        forget_choices()
        forget_carry()
        shown = i18n.language()
        pair = self._pair_found
        self._report({"INFO"}, tr("Roads brought to the advance «{next}»: {done} calculated and {left} left uncalculated", next=pair.next_name, done=len(report.created), left=len(report.pending)))
        for item in report.uncalculated:
            cause = item.cause.text(shown) if item.cause is not None else ""
            self._report({"WARNING"}, tr("«{name}» is left uncalculated: {cause}", name=item.name, cause=cause))
        if report.chain is not None:
            for notice in report.chain.notices():
                self._report({"WARNING" if notice.severity == "warning" else "INFO"}, notice.text(shown))

    def _told_cancelled(self) -> None:
        """Lo que se dice cuando un fallo corta los pasos: lo calculado queda hecho y el resto, sin calcular."""
        self._report({"WARNING"}, self._cancelled_text())

    # --- En pasos (_StepsModal) ------------------------------------------------------------------------------------------------

    def _status_text(self, step: Progress) -> str:
        percent = max(0, min(100, int(100 * step.done / step.total))) if step.total else 0
        return tr("Calculating the roads… {percent} % · Esc: cancel", percent=percent)

    def _cancelled_text(self) -> str:
        outcome = getattr(self, "_outcome", None)
        carried = getattr(self, "_carried", None)
        pending = outcome.pending if outcome is not None else ()
        if carried is None:  # Esc antes de que se escribiera nada
            return tr("Cancelled: nothing has been brought")
        if not pending:  # todas calculadas: solo quedó sin poner al día la capa de entidades
            return tr("Cancelled: all the roads are already calculated; the layer of entities is updated by the next order of entities or by «Recalculate what is out of date»")
        names = self._names(pending)
        return tr("Cancelled: what is already calculated stays done and the rest is left uncalculated ({names}): calculate them with «Calculate…» of the Entity ▾ menu", names=names)

    def _result(self, context: Any, step: Progress) -> set[str] | None:
        """Con el proyecto cerrado se para sin dejar nada a medias y lo dice; con el informe del cálculo, lo da (:meth:`_finished`)."""
        if project_session.current() is not getattr(self, "_project", None):
            return self._fail(context, tr("The project was closed while the roads were being calculated: what was already calculated stays done and the rest is left uncalculated"))
        if step.result is None:
            return None
        self._done(context)
        self._finished(step.result)
        return {"FINISHED"}

    def modal(self, context: Any, event: Any) -> set[str]:
        try:
            return _StepsModal.modal(self, context, event)  # type: ignore[arg-type]
        except Exception as exc:  # noqa: BLE001 - los pasos cerrados no dejan nada a medias
            LOGGER.error("«%s» se ha parado", self.COMMAND, exc_info=exc)
            return self._fail(context, self._error_text(exc))


classes: tuple[type, ...] = (GEOBLENDER_OT_res_carry_roads,)
"""La clase real de «Traer las pistas al avance siguiente…» (T65)."""
