# SPDX-License-Identifier: GPL-3.0-or-later
"""«Hallazgos del plan…» (spec 022, T44; HU-022-4; RF-022-03, 04, 18, 19, 21, 30; plan 022 §5.5; UI-01, UI-09, UI-11, UI-13, UI-16, UI-18; ``paneles-contextuales.md`` §3.12).

``geoblender.res_show_plan_findings`` es una orden **interna** (sin entrada de menú: la abren el botón del resumen de «Definir fases…», «Comprobar fases…», «Reparar fases…» y «Avances por periodo…», la
ficha de una fase y de un avance y el panel del plan) que **lista los hallazgos de las fases o de los avances, cada uno con su «Ir a»**, en una ventana (``bl.ui.plan_findings``). **No calcula, no escribe y no
corrige nada** (§4.4): lee lo que ya hay —los hallazgos guardados de una partición (``res_pfn_``) o de un plan (``res_afn_``) en una versión, o los del cálculo abierto en memoria, que es lo único que dejan
«Comprobar fases…» y los avances antes de crearse— con ``reserves.plan_findings`` y no pide escribir en el proyecto: vale en solo lectura y con la versión no editable.

Sus propiedades son de texto y están ocultas (las pone quien la lanza): ``source`` (``held`` el cálculo abierto, ``phases`` una partición o ``advances`` un plan), ``code`` (el código de la partición o del plan:
sin él, la última partición o el primer plan con avances de la versión), ``version`` (el uid de la versión: sin ella, la activa), ``subject`` y ``kind`` (la fase o el avance y el tipo por los que arranca
filtrada). Desde la interfaz abre la ventana (``invoke_props_dialog``: su botón es «Cerrar los hallazgos» y no hace nada más); desde un guion, la lista entera en el informe, una línea por hallazgo.
Cerrar la ventana (el botón o Esc) suelta lo leído (UI-11, UI-16).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

import bpy
from bpy.props import BoolProperty, StringProperty

from ...core.errors import GeoblenderError
from ...core.i18n import tr
from ...core.versions import read as versions_read
from ...reserves import plan_state
from .. import compat
from ..scene import project_session
from ..scene import versions as scene_versions
from ..ui import plan_findings
from ..ui.commands import catalog, command_idname, described
from ..ui.commands import text as command_text
from . import res_plan
from .core_provenance import error_text
from .des import _HIDDEN, TRANSLATION_CONTEXT

SHOW = plan_findings.SHOW_FINDINGS
HELD, PHASES, ADVANCES = "held", "phases", "advances"
"""Lo que lista: el cálculo abierto, una partición o un plan."""


class GEOBLENDER_OT_res_show_plan_findings(bpy.types.Operator):
    """Show the findings of the phases or of the advances, each one with «Go to»: it corrects and writes nothing"""

    bl_idname = SHOW
    bl_label = "Plan findings…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    source: StringProperty(default="", options=_HIDDEN)  # type: ignore[valid-type]
    code: StringProperty(default="", options=_HIDDEN)  # type: ignore[valid-type]
    version: StringProperty(default="", options=_HIDDEN)  # type: ignore[valid-type]
    subject: StringProperty(default="", options=_HIDDEN)  # type: ignore[valid-type]
    kind: StringProperty(default="", options=_HIDDEN)  # type: ignore[valid-type]
    in_dialog: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Solo pide un proyecto abierto: lee y no escribe (vale en solo lectura y con la versión no editable); sin él, dice por qué."""
        if project_session.current() is None:
            cls.poll_message_set(tr("Open a project"))  # type: ignore[attr-defined]
            return False
        return True

    @classmethod
    def description(cls, context: Any, properties: Any) -> str:
        """Su descripción del catálogo."""
        return described(context, SHOW, (cls.__doc__ or "").strip())

    # --- Lo que lista ------------------------------------------------------------------------------

    def _listing(self) -> Any:
        """La lista de hallazgos pedida (``reserves.plan_findings.FindingList``), leída sin escribir nada. :class:`ValueError` con el objeto, el valor y qué hacer (UI-09) si no hay de dónde sacarla."""
        from ...reserves import plan_findings as domain  # al usarlo: habilitar no carga el dominio

        source = self.source.strip().lower()
        if source == HELD:
            held = res_plan.calculation()
            if held is None:
                raise ValueError(tr("There is no open calculation: compute first"))
            if held.mode == "advances":
                return domain.held_advance_findings(held.calculation.findings, held.calculation.prepared.plan, title=held.title, version=held.version)
            return domain.held_phase_findings(held.calculation.findings, title=held.title, name=held.name, version=held.version)
        if source not in (PHASES, ADVANCES):
            raise ValueError(tr("Say what to list: «{value}» is not the open calculation, a partition or a plan", value=self.source))
        project = project_session.current()
        version_uid = self.version.strip() or scene_versions.active_version() or ""
        if project is None:
            raise ValueError(tr("Open a project"))
        if not version_uid:
            raise ValueError(tr("Choose the active version first: Project ▸ Versions ▸ Active version"))
        with project.read() as conn:
            found = versions_read.version(conn, version_uid)
            version = version_uid if found is None else str(found.code)
            if source == PHASES:
                partitions = plan_state.partitions(conn, version_uid)
                if not partitions:
                    raise ValueError(tr("No phases in this version: {path}", path=res_plan._where(res_plan.DEFINE)))  # noqa: SLF001
                code = self.code.strip() or partitions[-1].code
                if code not in [item.code for item in partitions]:  # el código no se enseña (UI-08): los nombres de las que hay
                    raise ValueError(tr("The partition asked for is not in {version}: choose one of its partitions: {names}", version=version,
                                        names=", ".join(f"«{item.name}»" for item in partitions)))
                return domain.read_phase_findings(conn, code, version_uid)
            plans = domain.advance_plans(conn, version_uid)
            if not plans:
                raise ValueError(tr("No advances have been created in this version: {path}", path=res_plan._where(res_plan.ADVANCES)))  # noqa: SLF001
            code = self.code.strip() or plans[0][0]
            if code not in [item[0] for item in plans]:
                raise ValueError(tr("The plan asked for has no advances in {version}: choose one that has them: {names}", version=version, names=", ".join(f"«{item[1]}»" for item in plans)))
            return domain.read_advance_findings(conn, code, version_uid)

    def _read(self) -> Any | None:
        """:meth:`_listing` con sus errores dichos en el informe (``None`` si no se pudo)."""
        try:
            return self._listing()
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc))
        return None

    # --- La ventana --------------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Lee lo pedido (sin escribir nada), deja la lista en la ventana (con los filtros por ``subject`` y ``kind`` si los hay) y la abre; si no hay de dónde sacarla, lo dice y no abre nada."""
        found = self._read()
        if found is None:
            return {"CANCELLED"}
        plan_findings.show(found, kind=self.kind, subject=self.subject)
        self.in_dialog = True
        back = self._move_aside(context, event)
        try:
            return context.window_manager.invoke_props_dialog(self, width=res_plan.DIALOG_WIDTH, translate=False, title=command_text(catalog().commands[command_idname(SHOW)].label),
                                                              confirm_text=tr("Close the findings"))
        finally:
            if back is not None:
                back()

    def _move_aside(self, context: Any, event: Any) -> Callable[[], None] | None:
        """Si la pide un botón de **otra ventana** (el resumen de un cálculo, el panel del plan), mueve el cursor contra el borde derecho de la ventana de Blender —Blender centra el diálogo en el cursor— para que la
        ventana de hallazgos **no tape la que ya estaba abierta** (H3-2); devuelve lo que lo devuelve a donde estaba (se llama en cuanto el diálogo está abierto) o ``None`` si no hace falta o no se puede
        (sin ventana ni evento, como en un guion o ``blender -b``)."""
        window = getattr(context, "window", None)
        if self.source not in (HELD, ADVANCES) or window is None or event is None:
            return None
        try:
            origin = (int(event.mouse_x), int(event.mouse_y))
            window.cursor_warp(*plan_findings.side_position((window.width, window.height), res_plan.DIALOG_WIDTH, compat.ui_scale()))
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

        def back() -> None:
            try:
                window.cursor_warp(*origin)
            except (AttributeError, RuntimeError, ReferenceError):
                pass

        return back

    def draw(self, context: Any) -> None:
        """La ventana de lo ya leído (``bl.ui.plan_findings.draw``): no lee el proyecto."""
        plan_findings.draw(self.layout, res_plan.DIALOG_WIDTH)

    def execute(self, context: Any) -> set[str]:
        """El botón de la ventana («Cerrar los hallazgos»): la suelta y no hace nada más. Desde un guion, lista lo pedido en el informe —el recuento y un aviso por hallazgo, con su tipo, de quién es, el lugar y
        lo que mide— sin dejar nada leído en memoria: **no escribe ni corrige nada**."""
        if self.in_dialog:
            plan_findings.clear()
            return {"FINISHED"}
        found = self._read()
        if found is None:
            return {"CANCELLED"}
        wanted = found.matching(self.kind.strip(), self.subject.strip())
        self.report({"INFO"}, tr("{count} findings in {where}", count=len(wanted), where=found.where))
        if not wanted:
            self.report({"INFO"}, found.empty_text(self.kind.strip(), self.subject.strip()))
        for entry in wanted:
            self.report({"WARNING"}, entry.report_text)
        return {"FINISHED"}

    def cancel(self, context: Any) -> None:
        """Esc o cerrar la ventana: suelta lo leído (UI-11, UI-16)."""
        plan_findings.clear()


classes: tuple[type, ...] = (GEOBLENDER_OT_res_show_plan_findings,)
"""La clase real de «Hallazgos del plan…» (T44)."""
