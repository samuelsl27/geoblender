# SPDX-License-Identifier: GPL-3.0-or-later
"""La ficha de una fase y de un avance en «Elemento activo» (spec 022, T37; HU-022-5; RF-022-30; ADR-0032; plan 022 §5.5; ``paneles-contextuales.md`` §3.12; UI-07, UI-08, UI-25, UI-26, UI-29, UI-31).

:func:`install` pone (:func:`bl.ui.view_panels.register_object_lines`) quien da las líneas más de los objetos ``PHASE`` y ``ADVANCE`` (:func:`phase_lines`, :func:`advance_lines`) en la ficha del elemento
activo y en las «Cifras de la selección»; :func:`uninstall` las quita (registro simétrico). **Dibujar no lee el proyecto**: las líneas se leen con ``view_panels.read_card`` (al cambiar el objeto activo o el
proyecto) y de ``reserves.advance_card`` —el dominio de lectura— y este módulo solo las pasa a :class:`~.view_panels.CardLine` (con su «Ir a»: ``ROW_PLACE``, ``x;y;radio`` como en las listas de la 012,
que :mod:`bl.ui.card` dibuja con su botón). **Nada se calcula** (RF-022-30): lo que sale es lo guardado de la operación vigente, con su tipo y sus marcas.

**Las cifras son las del objeto** (T57; H3-7; UI-07, UI-29): los objetos ``PHASE`` y ``ADVANCE`` se registran con ``own_figures``, así que la ficha del dato no lista las cifras de **toda** su operación (las de todas las
fases, con 12 decimales y el código de la partición); salen solo las suyas, con el formato de ``reserves.plan_format``. Y :func:`install` pone también **el lector de títulos** de los datos de ``res``
(``core.views.titles``; ``reserves.plan_names``): la ficha, sus entradas y sus derivados dicen el nombre que dio la persona y nunca ``res_phs_phs_001`` (H3-1; UI-08).
"""

from __future__ import annotations

from typing import Any

from ...core.datasets import registry as dataset_registry
from ...core.views import titles as core_titles
from ..scene import phase_views
from . import constraint_panels, view_panels
from .card import ROW_FINDINGS, ROW_PLACE
from .view_panels import ROW_FIELD, ROW_FIGURE, ROW_HEADING, ROW_MARKS, ROW_NONE, CardLine

PREFIX = "res_"
"""El comienzo de los nombres de los datos de ``res`` (el del lector de títulos; ``reserves.plan_names.PREFIX``)."""
_KINDS = {"field": ROW_FIELD, "heading": ROW_HEADING, "figure": ROW_FIGURE, "marks": ROW_MARKS, "none": ROW_NONE, "place": ROW_PLACE, "findings": ROW_FINDINGS}


def _line(entry: Any) -> CardLine:
    """Una línea del dominio (``reserves.advance_card.CardEntry``) como línea de la ficha; la que lleva lugar, con su «Ir a», y la que enlaza la ventana de hallazgos (T44), con lo que esta necesita."""
    if entry.kind == "findings":
        return CardLine(ROW_FINDINGS, entry.text, uid=";".join(entry.scope))
    if entry.place is not None:
        x, y, area = entry.place
        return CardLine(ROW_PLACE, entry.text, alert=entry.alert, uid=";".join(constraint_panels.place_of(x, y, area)))
    return CardLine(_KINDS[entry.kind], entry.text, alert=entry.alert)


def _record(project: Any, conn: Any, obj: Any) -> Any:
    """El dato (``res_phs_`` o ``res_pad_``) que muestra ``obj``, leído con ``conn``; ``None`` si el proyecto ya no lo tiene."""
    uid = str(getattr(getattr(obj, "geoblender", None), "dataset_uid", "") or "")
    return dataset_registry.get(conn, uid) if uid else None


def phase_lines(project: Any, obj: Any) -> list[CardLine]:
    """Las líneas más que enseñan «Elemento activo» y «Cifras de la selección» de un objeto ``PHASE`` (``view_panels.register_object_lines``): las de ``reserves.advance_card.phase_card`` de su fase.
    Ninguna si el objeto no dice qué fase es o el proyecto ya no tiene su dato. Solo lee."""
    from ...reserves import advance_card  # al usarlo: registrar no lo carga

    name = str(obj.get(phase_views.PHASE_PROPERTY, "") or "")
    if not name:
        return []
    with project.read() as conn:
        record = _record(project, conn, obj)
        return [] if record is None else [_line(entry) for entry in advance_card.phase_card(project, conn, record, name)]


def advance_lines(project: Any, obj: Any) -> list[CardLine]:
    """Las líneas más de un objeto ``ADVANCE``: las de ``reserves.advance_card.advance_card`` de su frente y su periodo. Ninguna si el objeto no dice cuáles son o el proyecto ya no tiene su dato.
    Solo lee."""
    from ...reserves import advance_card  # al usarlo: registrar no lo carga

    front, period = str(obj.get(phase_views.FRONT_PROPERTY, "") or ""), str(obj.get(phase_views.PERIOD_PROPERTY, "") or "")
    if not front or not period:
        return []
    with project.read() as conn:
        record = _record(project, conn, obj)
        return [] if record is None else [_line(entry) for entry in advance_card.advance_card(project, conn, record, period, front)]


def install() -> None:
    """Pone las líneas más de la ficha de los objetos ``PHASE`` y ``ADVANCE`` (con sus propias cifras) y el lector de títulos de los datos de ``res``; idempotente."""
    view_panels.register_object_lines(phase_views.PHASE_KIND, phase_lines, own_figures=True)
    view_panels.register_object_lines(phase_views.ADVANCE_KIND, advance_lines, own_figures=True)
    core_titles.register_title_reader(PREFIX, phase_views.own_title)


def uninstall() -> None:
    """Quita lo que puso :func:`install`; idempotente."""
    view_panels.unregister_object_lines(phase_views.PHASE_KIND, phase_lines)
    view_panels.unregister_object_lines(phase_views.ADVANCE_KIND, advance_lines)
    core_titles.unregister_title_reader(PREFIX, phase_views.own_title)
