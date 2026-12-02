# SPDX-License-Identifier: GPL-3.0-or-later
"""La ventana de hallazgos de las fases y de los avances (spec 022, T44; HU-022-4; RF-022-03, 04, 18, 19, 21, 30; plan 022 §5.5; UI-01, UI-07, UI-09, UI-11, UI-13, UI-25, UI-28, UI-31, UI-34).

**Dibuja lo ya leído y no calcula ni escribe nada** (§4.4 de la spec: las comprobaciones dan hallazgos y nunca corrigen): ``bl.ops.res_plan_findings`` lee **lo guardado** (``res_pfn_``, ``res_afn_``) o **el cálculo
abierto en memoria** con ``reserves.plan_findings`` y deja aquí la lista (:func:`show`); este módulo la pone en ``WindowManager.geoblender_res_panels`` (las filas ya presentadas y los dos filtros) y la
dibuja (:func:`draw`): de dónde son y la versión, **un solo aviso** de que un hallazgo no corrige nada (UI-09, UI-23: no uno por hallazgo), si no hay Vista 3D, los filtros por **tipo** y por **avance o fase**
(enumerados dinámicos de lo leído: cambiar un filtro solo vuelve a filtrar, sin leer el proyecto), cuántos se ven de cuántos hay, la lista (la misma ``GEOBLENDER_UL_res_plan_items`` del plan) y, del elegido, todo lo
suyo —el tipo, de quién es, el lugar, lo que mide— y su botón **«Ir a»** (``geoblender.core_go_to_place``, el de las listas de la 012: el lugar absoluto como texto y el radio de su área). Sin hallazgos que enseñar, **dice por
qué y qué hacer** (UI-13). :func:`clear` lo suelta todo (cerrar la ventana, cambiar de proyecto, desactivar Geoblender: UI-11, UI-16).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import bpy

from ...core.i18n import tr
from ..props.res import WINDOW_MANAGER_PROPERTY
from ..scene import project_session
from . import constraint_panels, des_panels
from . import views as ui_views

if TYPE_CHECKING:
    from ...reserves.plan_findings import FindingList

__all__ = [
    "ANY",
    "FINDING_ROWS",
    "SHOW_FINDINGS",
    "SIDE_MARGIN_PX",
    "clear",
    "draw",
    "install",
    "kind_items",
    "listing",
    "project_changed",
    "rows_filtered",
    "show",
    "side_position",
    "subject_items",
    "uninstall",
    "view",
]

SHOW_FINDINGS = "geoblender.res_show_plan_findings"
ITEMS_LIST = "GEOBLENDER_UL_res_plan_items"
"""La lista de las filas del plan (``bl.ui.plan_panels``): el nombre de la fila y su aviso."""
ANY = "ANY"
"""El identificador de «cualquiera» de los dos filtros."""
FINDING_ROWS = 5
"""Las filas que enseña la lista antes de desplazarse (UI-01: con ellas y el detalle, la ventana cabe a 1,5556)."""
_ITEM_ANY_KIND = 0


@dataclass(eq=False)
class _State:
    """Lo leído de la ventana abierta: la lista (``listing``) y los elementos de los dos filtros (listas vivas del módulo: Blender no copia lo que devuelve un ``items``)."""

    listing: Any = None
    kinds: list[tuple[str, str, str, int]] = field(default_factory=list)
    subjects: list[tuple[str, str, str, int]] = field(default_factory=list)
    quiet: bool = False


_STATE = _State()


def view() -> Any | None:
    """``WindowManager.geoblender_res_panels`` (``None`` sin la extensión registrada)."""
    manager = getattr(bpy.context, "window_manager", None)
    return getattr(manager, WINDOW_MANAGER_PROPERTY, None)


def listing() -> FindingList | None:
    """La lista que enseña la ventana abierta (``None``: ninguna)."""
    return _STATE.listing  # type: ignore[no-any-return]


def kind_items(_view: Any, _context: Any) -> list[tuple[str, str, str, int]]:
    """Los elementos del filtro por tipo: «Cualquier tipo» y los tipos que hay (no lee nada)."""
    return _STATE.kinds or [(ANY, tr("Any type"), "", _ITEM_ANY_KIND)]


def subject_items(_view: Any, _context: Any) -> list[tuple[str, str, str, int]]:
    """Los elementos del filtro por fase o avance: «Cualquier fase» o «Cualquier avance» y los que tienen algún hallazgo (no lee nada)."""
    return _STATE.subjects or [(ANY, tr("Any advance"), "", _ITEM_ANY_KIND)]


SIDE_MARGIN_PX = 24.0
"""Lo que deja la ventana de hallazgos entre ella y el borde derecho de la ventana de Blender, a escala 1,0."""


def side_position(window_px: tuple[float, float], dialog_px: float, scale: float) -> tuple[int, int]:
    """Dónde poner el cursor (px de la ventana de Blender; el origen, abajo a la izquierda) para que un diálogo de ``dialog_px`` px a escala 1,0 —que Blender centra en el cursor— se abra **contra el borde
    derecho** de la ventana y a media altura (T59, H3-2): la ventana de hallazgos, que se abre desde el resumen de otro diálogo o desde el panel del plan, **no tapa el que ya estaba abierto**."""
    half = dialog_px * scale / 2.0
    x = max(half, float(window_px[0]) - half - SIDE_MARGIN_PX * scale)
    return int(x), int(float(window_px[1]) / 2.0)


def _wanted(identifier: str) -> str:
    """Lo que filtra un identificador de los filtros: nada (``""``) para «cualquiera»."""
    return "" if identifier == ANY else identifier


def _fill(shown: Any) -> None:
    """Rellena las filas de ``shown`` con lo que deja pasar el filtro (nunca lee el proyecto): el tipo y de quién, el lugar de «Ir a» como ``x;y;radio`` (texto; vacío si no lo tiene), todas sus líneas y si impide
    crear la partición."""
    found = _STATE.listing
    shown.finding_rows.clear()
    if found is None:
        shown.finding_index = 0
        return
    for entry in found.matching(_wanted(str(shown.finding_kind)), _wanted(str(shown.finding_subject))):
        row = shown.finding_rows.add()
        row.name = entry.short_text
        row.code = "" if entry.place is None else ";".join(constraint_panels.place_of(entry.place[0], entry.place[1], entry.radius_basis_m2))
        row.detail = ""
        row.info = "\n".join(entry.lines)
        row.alert = bool(entry.blocking)
    shown.finding_index = 0


def show(found: FindingList, *, kind: str = "", subject: str = "") -> None:
    """Deja ``found`` como la lista de la ventana, con los filtros en ``kind`` (el código del tipo) y ``subject`` (la fase o el avance) si los hay (si no están en la lista, «cualquiera»), y rellena las filas."""
    _STATE.listing = found
    number = 0
    _STATE.kinds = [(ANY, tr("Any type"), "", number)]
    for code, text in found.kinds:
        number += 1
        _STATE.kinds.append((code, text, "", number))
    number = 0
    _STATE.subjects = [(ANY, found.subject_any, "", number)]
    for key, name in found.subjects:
        number += 1
        _STATE.subjects.append((key, name, "", number))
    shown = view()
    if shown is None:
        return
    _STATE.quiet = True
    try:
        shown.finding_kind = kind if any(item[0] == kind for item in _STATE.kinds) else ANY
        shown.finding_subject = subject if any(item[0] == subject for item in _STATE.subjects) else ANY
    finally:
        _STATE.quiet = False
    _fill(shown)


def rows_filtered() -> None:
    """Cambió un filtro: vuelve a filtrar lo leído, sin leer el proyecto."""
    shown = view()
    if _STATE.quiet or shown is None or _STATE.listing is None:
        return
    _fill(shown)


def clear() -> None:
    """Suelta lo leído y vacía la lista y los filtros: cerrar la ventana, cambiar de proyecto y desactivar Geoblender no dejan nada (UI-11, UI-16)."""
    _STATE.listing = None
    _STATE.kinds, _STATE.subjects = [], []
    shown = view()
    if shown is None:
        return
    _STATE.quiet = True
    try:
        shown.finding_kind = ANY
        shown.finding_subject = ANY
    except (TypeError, ValueError, AttributeError):  # la extensión se está quitando
        pass
    finally:
        _STATE.quiet = False
    shown.finding_rows.clear()
    shown.finding_index = 0


def project_changed(_project: Any) -> None:
    """Otro proyecto o ninguno: lo leído era del anterior y se suelta."""
    clear()


# --- Dibujo ---------------------------------------------------------------------------------------------------------------------------------


def draw(layout: Any, width_px: int) -> None:
    """La ventana de hallazgos en un diálogo de ``width_px``, de lo ya leído (nunca lee el proyecto; UI-28: cada texto, partido al ancho; UI-09: el aviso, una vez)."""
    shown, found = view(), _STATE.listing
    if shown is None or found is None:
        des_panels.draw_wrapped(layout, tr("No findings to show: open the window from the sheet of a phase or of an advance, from the summary of a calculation or from the panel of the plan"), width_px)
        return
    des_panels.draw_wrapped(layout, found.where, width_px)
    des_panels.draw_wrapped(layout, tr("A finding warns and corrects nothing: the layers and the surfaces stay as they are"), width_px)
    if ui_views.target_view3d(bpy.context) is None:
        des_panels.draw_wrapped(layout, tr("There is no 3D view in this window: «Go to» is disabled"), width_px, alert=True)
    kind, subject = _wanted(str(shown.finding_kind)), _wanted(str(shown.finding_subject))
    if found.entries:
        layout.prop(shown, "finding_kind", text=tr("Type"), translate=False)
        layout.prop(shown, "finding_subject", text=found.subject_label, translate=False)
        des_panels.draw_wrapped(layout, tr("{shown} of {total} findings", shown=len(shown.finding_rows), total=len(found.entries)), width_px)
    empty = found.empty_text(kind, subject)
    if empty:
        des_panels.draw_wrapped(layout, empty, width_px)
        return
    layout.template_list(ITEMS_LIST, "findings", shown, "finding_rows", shown, "finding_index", rows=FINDING_ROWS)
    rows = shown.finding_rows
    if not len(rows):
        return
    chosen = rows[min(max(int(shown.finding_index), 0), len(rows) - 1)]
    detail = layout.box()
    for number, line in enumerate(str(chosen.info).splitlines()):
        des_panels.draw_wrapped(detail, line, width_px, alert=number == 0)
    if chosen.code:
        parts = str(chosen.code).split(";")
        if len(parts) == 3:
            line = detail.row()
            line.alignment = "LEFT"
            button = line.operator(constraint_panels.GO_TO_PLACE, text=tr("Go to"), translate=False)
            button.x, button.y, button.radius = parts  # texto: las coordenadas absolutas nunca son un float32 (ADR-0005)


# --- Registro -------------------------------------------------------------------------------------------------------------------------------


def install() -> None:
    """Se apunta a los cambios de proyecto de la sesión (:func:`project_changed`); idempotente."""
    if project_changed not in project_session.listeners():
        project_session.add_listener(project_changed)


def uninstall() -> None:
    """Quita la escucha y suelta lo leído (desactivar Geoblender con la ventana abierta no deja nada); idempotente."""
    project_session.remove_listener(project_changed)
    clear()
