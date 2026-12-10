# SPDX-License-Identifier: GPL-3.0-or-later
"""El cuerpo de la ficha del elemento activo (spec 019, T09; HU-019-1; RF-019-06, RF-019-14; plan 019 §5.1).

Dibuja, en dos cajas, las filas ya leídas del proyecto (``WindowManager.geoblender_view_panels.card``, que escribe
``bl.ui.view_panels.read_card``; dibujar **no lee** el proyecto):

- **Ficha** (UI-26): el nombre y el tipo del dato, su versión y su estado, si está al día en la vista, la operación que
  escribió su contenido, sus coordenadas absolutas **como texto validado** (RF-019-14: ninguna propiedad de la ficha es
  ``FloatProperty``), sus cifras con su insignia de tipo (MEDIDO, CALCULADO, ADOPTADO, HIPÓTESIS) y las líneas más de su
  módulo (la corta, la pista…);
- **Procedencia**: sus entradas (↑) y derivados (↓) y el botón de la cadena entera (``geoblender.core_show_lineage``);
  «sin procedencia aún» si no tiene ni operación ni entradas ni derivados.

Antes estaba en la barra N (``view_panels``); allí queda una línea con un botón que lleva aquí (UI-29). Lo dibuja
``bl.ui.element_panel``. Las etiquetas pasan por ``bl.ui.labels`` (partidas al ancho del área).
"""

from __future__ import annotations

from typing import Any

from ...core.i18n import tr
from ..scene import project_session, views
from . import constraint_panels, labels, view_panels
from .view_panels import ROW_HEADING, ROW_ITEM, ROW_NAME, ROW_NONE, ROW_VIEW

ROW_PLACE = "place"
"""Una fila con su «Ir a» (``uid`` = ``x;y;radio``, el lugar como texto): la de un hallazgo de una fase, de un avance, de una corta o de una lista de la accesibilidad (spec 022, T37; UI-09)."""
ROW_FINDINGS = "findings"
"""Una fila con el botón que abre la ventana de hallazgos (``geoblender.res_show_plan_findings``; ``uid`` = ``origen;código;versión;fase o periodo``, texto): la de la ficha de una fase y de un avance con
hallazgos (spec 022, T44; RF-022-30)."""
SHOW_FINDINGS = "geoblender.res_show_plan_findings"
ROW_OPEN = "profile_open"
"""Una fila con el botón que abre un perfil guardado en el alzado (``geoblender.gis_open_profile``; ``uid`` = ``nombre;versión``): la de la
ficha de un perfil (spec 028, T11; RF-028-09)."""
OPEN_PROFILE = "geoblender.gis_open_profile"
BOX_MARGIN_PX = 12.0
"""Lo que quitan a las etiquetas el borde y el relleno de una caja (``layout.box()``)."""

draw_lines = view_panels._draw_lines  # noqa: SLF001 - el mismo ayudante que el resto de paneles de la vista


def view_text(obj: Any) -> tuple[str, bool]:
    """Si ``obj`` está al día en la vista (``Object.geoblender.view_state``): el texto y si va en alerta."""
    state = str(getattr(getattr(obj, view_panels.OBJECT_PROPERTY, None), "view_state", "CURRENT"))
    if state == views.VIEW_OUTDATED:
        return tr("In the view: not up to date: Refresh (F5)"), True
    if state == views.VIEW_UNBACKED:
        return tr("In the view: unbacked in the project"), True
    return tr("In the view: up to date"), False


_PROVENANCE_KINDS = frozenset({view_panels.ROW_ITEM, view_panels.ROW_NONE, view_panels.ROW_FIGURE,
                               view_panels.ROW_MARKS})
"""Las filas que solo hay en los apartados de procedencia (entradas, derivados y cifras): cualquier otra, no."""


def split_rows(rows: Any) -> tuple[list[Any], list[Any]]:
    """Las filas de la ficha partidas en las de la caja «Ficha» (el dato, su estado, su operación, su posición y las
    líneas más de su módulo) y las de «Procedencia» (↑ entradas, ↓ derivados y las cifras de su operación, con sus
    títulos y sus elementos): desde el primer título de apartado, lo que es de un apartado va a «Procedencia»; una
    línea de dato suelta (``ROW_FIELD``…), a la «Ficha»."""
    card: list[Any] = []
    provenance: list[Any] = []
    in_section = False
    for row in rows:
        if row.kind == ROW_HEADING:
            in_section = True
        (provenance if in_section and (row.kind == ROW_HEADING or row.kind in _PROVENANCE_KINDS) else card).append(row)
    return card, provenance


def own_label(obj: Any) -> str:
    """El rótulo que la persona dio al objeto (``Object.geoblender.look.label``; RF-019-07), '' si no lo hay."""
    look = getattr(getattr(obj, view_panels.OBJECT_PROPERTY, None), "look", None)
    return str(getattr(look, "label", "") or "").strip()


def with_label(rows: Any, obj: Any) -> list[Any]:
    """Las filas de la «Ficha» con el rótulo como nombre del dato (como lo ve el Outliner, T41 a) y el nombre de origen
    como dato secundario justo debajo; sin rótulo, las mismas filas. Es solo cómo se ve: no toca el proyecto."""
    label = own_label(obj)
    shown: list[Any] = []
    for row in rows:
        if label and row.kind == ROW_NAME:
            shown.append(view_panels.CardLine(ROW_NAME, label, row.icon, row.alert, row.uid))
            shown.append(view_panels.CardLine(view_panels.ROW_FIELD, tr("Source name: {name}", name=row.text)))
        else:
            shown.append(row)
    return shown


def _draw_rows(layout: Any, rows: Any, obj: Any, width: float) -> None:
    for row in rows:
        if row.kind == ROW_VIEW:
            text, alert = view_text(obj)
            draw_lines(layout, text, width, alert=alert)
            continue
        if row.kind == ROW_PLACE:  # un hallazgo con su lugar: su texto y, debajo, «Ir a» (en su propia fila: junto al texto lo cortaría con «…», H3-7)
            draw_lines(layout.column(align=True), row.text, width, icon=row.icon or "NONE", alert=row.alert)
            parts = str(row.uid).split(";")
            if len(parts) == 3:
                line = layout.row()
                line.alignment = "LEFT"
                button = line.operator(constraint_panels.GO_TO_PLACE, text=tr("Go to"), translate=False)
                button.x, button.y, button.radius = parts  # texto: las coordenadas absolutas nunca son un float32 (ADR-0005)
            continue
        if row.kind == ROW_FINDINGS:  # el enlace a la ventana de hallazgos de esta fase o de este avance, en su propia fila
            parts = str(row.uid).split(";")
            if len(parts) == 4:
                line = layout.row()
                line.alignment = "LEFT"
                button = line.operator(SHOW_FINDINGS, text=row.text, icon="VIEWZOOM", translate=False)
                button.source, button.code, button.version, button.subject = parts
            continue
        if row.kind == ROW_OPEN:  # el botón que abre el perfil guardado en el alzado, en su propia fila
            name, _sep, version = str(row.uid).partition(";")
            line = layout.row()
            line.alignment = "LEFT"
            button = line.operator(OPEN_PROFILE, text=row.text, icon="FCURVE", translate=False)
            button.profile_name, button.version_uid = name, version
            continue
        if row.kind == ROW_HEADING:
            layout.separator()
        sub = layout.column(align=True)
        sub.active = row.kind != ROW_NONE
        draw_lines(sub, row.text, width, icon=row.icon or "NONE", alert=row.alert)


def draw_card(layout: Any, context: Any) -> None:
    """El contenido de «Ficha» y «Procedencia» del objeto activo, ya leído; o por qué no hay. No lee el proyecto."""
    width = labels.sidebar_width(context) - BOX_MARGIN_PX
    view = view_panels._view(context)  # noqa: SLF001
    project = project_session.current()
    obj = view_panels._active_object(context)  # noqa: SLF001
    uid, owner = view_panels.shown_by(obj)
    if view is None or project is None or not uid or owner != project.uid:
        draw_lines(layout, view_panels.not_shown_text(obj), width, icon="INFO")
        return
    if view.card_uid != uid or view.card_project != owner:
        draw_lines(layout, tr("Reading the project data of the active object…"), width, icon="TIME")
        return
    if not view.card_found:
        draw_lines(layout, tr("The project no longer has the data of this object"), width, icon="ERROR", alert=True)
        return
    card, provenance = split_rows(view.card)
    sheet = layout.box()
    sheet.label(text=tr("Element card"), icon="INFO", translate=False)
    _draw_rows(sheet, with_label(card, obj), obj, width)
    origin = layout.box()
    origin.label(text=tr("Provenance"), icon="NODETREE", translate=False)
    if not any(row.kind == ROW_ITEM for row in provenance) and any(
            row.text == tr("Operation: {operation}", operation=view_panels.NO_VALUE) for row in card):
        draw_lines(origin, tr("No provenance yet"), width)
    _draw_rows(origin, provenance, obj, width)
    button = origin.operator(view_panels.SHOW_LINEAGE, text=tr("Provenance"), icon="NODETREE", translate=False)
    button.item_uid = uid
