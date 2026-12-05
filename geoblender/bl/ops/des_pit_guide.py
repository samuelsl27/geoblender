# SPDX-License-Identifier: GPL-3.0-or-later
"""Dibujar la guía de una rampa por guía en la vista (spec 032, T17; HU-032-1; RF-032-24, D-9; plan 032 §5.3.3, §5.5 y S-3; UI-16, UI-17, UI-31, UI-32).

«Dibujar la guía en la vista…» (:class:`GEOBLENDER_OT_des_draw_pit_guide`, ``geoblender.des_draw_pit_guide``) es el botón del diálogo de la rampa
por guía, en la fila de su capa: una orden **modal** sobre la Vista 3D (mejor en planta) en la que cada clic añade un vértice **encajado a la
superficie** que se ve bajo el ratón (la de la corta, si está cargada: el rayo de la vista contra lo que dibuja la escena; un clic que no cae sobre
ninguna superficie no añade nada y lo dice), ``R`` marca (o desmarca) el último vértice como **revuelta**, Retroceso quita el último, Intro guarda y
Esc cancela. Mientras dura, la barra de estado dice las teclas (UI-32) y la vista dibuja la guía, el número de cada vértice y cada revuelta con
su rombo y su texto (UI-31: no solo el color); orbitar, encuadrar y hacer zoom siguen como siempre (los demás eventos pasan a Blender).

**Esc, cancelar o conmutar a Blender** (UI-16, UI-17) no dejan rastro: se quitan el dibujo y el texto de la barra, no se escribe nada en el
proyecto y vuelve el diálogo de la rampa como estaba. **Intro** comprueba la guía (``design.pit_guide_draw.check_drawn_guide``: dos vértices
distintos, sin cortarse, revueltas en vértices interiores; si no vale, lo dice y sigue el dibujo) y abre «Guardar la guía dibujada…»
(:class:`GEOBLENDER_OT_des_save_pit_guide`, interna), que pide el **nombre de la capa** (con uno propuesto) y la guarda en la operación de
proyecto ``des.draw_pit_guide`` (``design.pit_guide_draw.save_drawn_guide``): una capa de líneas del proyecto, como una importada. Después vuelve
el diálogo de la rampa **con esa capa elegida**, su línea y los vértices de las revueltas escritos. Cancelar ese diálogo tampoco escribe nada.

El diálogo de la rampa (``bl.ops.des_pit``) se recuerda en memoria al dibujarse (:func:`remember_ramp_dialog`; solo lo escrito, nada en el
proyecto) para volver a abrirlo (:func:`reopen_ramp_dialog`); sin pantalla (``blender -b``), no se abre nada. **Spec 032, T38** (lo que encontró
el H3): la orden se recuerda en la forma de Python de su ``bl_idname`` (:func:`python_idname`: la instancia da la de C, ``GEOBLENDER_OT_…``, y el
diálogo no volvía) y el botón del diálogo es de ``template_popup_confirm``, que **cierra el diálogo** al empezar el dibujo (uno corriente lo
dejaba abierto, tapando la vista y la guía); por eso la orden del diálogo dibuja su pie, «Guardar» y «Cancelar» (``bl.ops.des_pit``).
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

import blf
import bpy
import gpu
import numpy as np
from bpy.props import StringProperty
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader

from ...core.errors import GeoblenderError
from ...core.georef import GeoOrigin, local_to_world, world_to_local
from ...core.i18n import format_number, tr
from ...core.provenance.undo import UndoKind
from ...design import provenance
from ..scene import georef as scene_georef
from ..scene import undo_watch
from ..scene import versions as scene_versions
from .core_provenance import SESSION, ProvenanceAwareOperator, ensure_ready
from .des import (
    DIALOG_WIDTH,
    TRANSLATION_CONTEXT,
    DesignCommandAware,
    _FIELD,
    _HIDDEN,
    design_error_text,
    design_unavailable,
)

LOGGER = logging.getLogger("geoblender.bl.ops")
DRAW_GUIDE = "geoblender.des_draw_pit_guide"
"""La orden de «Dibujar la guía en la vista…» (el botón del diálogo de la rampa por guía)."""
SAVE_GUIDE = provenance.DRAW_PIT_GUIDE_COMMAND
"""La interna de «Guardar la guía dibujada…» (pide el nombre de la capa y la guarda)."""
ADD_KEYS = ("LEFTMOUSE",)
MARK_KEYS = ("R",)
UNDO_KEYS = ("BACK_SPACE",)
SAVE_KEYS = ("RET", "NUMPAD_ENTER")
CANCEL_KEYS = ("ESC",)
"""Las teclas del dibujo (plan 032 §5.3.3): clic añade, ``R`` marca la revuelta, Retroceso quita el último, Intro guarda y Esc cancela."""
GUIDE_COLOR = (0.95, 0.95, 0.95, 1.0)
SWITCHBACK_COLOR = (0.90, 0.45, 0.95, 1.0)
"""Los colores de la guía y de sus revueltas (los de la vista previa de la rampa por guía, ``bl.draw.pit``: el mismo concepto, el mismo aspecto)."""
LINE_PX = 2.0
POINT_PX = 7.0
DIAMOND_PX = 9.0
FONT_PX = 12.0
LIFT_M = 0.05
"""Lo que se levanta el dibujo sobre la superficie (m) para que no lo tape."""


# --- El diálogo de la rampa, recordado -------------------------------------------------------------------------------------------------

_DIALOG: dict[str, Any] = {}
"""Lo escrito en el diálogo de la rampa (la orden, el proyecto y la versión de entonces y sus valores): solo en memoria, **nada en el proyecto**."""
_SKIPPED = frozenset({"pit", "from_dialog"})
"""Lo que no se recuerda tal cual: la corta tecleada (se recuerda la elegida en la lista, como corta pedida) y la marca del botón «Guardar» del pie (T38)."""


def _typing_key() -> tuple[Any, str]:
    return (getattr(SESSION.project, "uid", None), scene_versions.active_version() or "")


def dialog_names() -> tuple[str, ...]:
    """Los nombres de las propiedades del diálogo de la rampa (las de «Rampa…» con el tipo «Por guía» y las de «Rampa por guía…»), en su orden y sin repetir."""
    from .des_pit import GEOBLENDER_OT_des_pit_guide_ramp, _PitRampDialog  # al usarlo: sin importaciones en círculo

    return tuple(dict.fromkeys((*_PitRampDialog.__annotations__, *GEOBLENDER_OT_des_pit_guide_ramp.__annotations__)))


def remember_ramp_dialog(operator: Any) -> None:
    """Recuerda, en memoria, lo escrito en el diálogo de la rampa ``operator`` (lo llama su ``draw``): con ello vuelve el diálogo tras dibujar la
    guía (:func:`reopen_ramp_dialog`). La corta, por la elegida en la lista."""
    values: dict[str, Any] = {}
    for name in dialog_names():
        if name in _SKIPPED:
            continue
        value = getattr(operator, name, None)
        if isinstance(value, (str, bool, int)):
            values[name] = value
    picked = values.pop("pit_pick", None)
    if picked not in (None, "", "NONE"):
        values["pit"] = picked
    _DIALOG.clear()
    _DIALOG.update(order=python_idname(str(getattr(operator, "bl_idname", ""))), key=_typing_key(), values=values)


def remembered_dialog() -> dict[str, Any]:
    """Lo recordado del diálogo de la rampa (una copia; vacía si no hay nada o es de otro proyecto o de otra versión)."""
    if not _DIALOG or _DIALOG.get("key") != _typing_key():
        return {}
    return {"order": _DIALOG["order"], "values": dict(_DIALOG["values"])}


def _has_screen(manager: Any) -> bool:
    """Si hay una pantalla donde abrir una ventana (no en un guion en segundo plano). Aparte para que las pruebas lo sustituyan."""
    return not bpy.app.background and manager is not None and bool(manager.windows)


def python_idname(idname: str) -> str:
    """El ``bl_idname`` de una orden en su forma de Python («geoblender.x»). La **instancia** de una orden registrada da la forma de C
    («GEOBLENDER_OT_x»; la clase, la de Python): las dos valen y salen iguales (spec 032, T38: con la de C, el diálogo de la rampa no volvía)."""
    module, marker, name = idname.partition("_OT_")
    if marker and module and name and "." not in idname:
        return f"{module.lower()}.{name}"
    return idname


def _order_of(idname: str) -> Any:
    """La orden de Blender de ``idname`` («geoblender.x» o «GEOBLENDER_OT_x»): ``bpy.ops.geoblender.x``."""
    module, _dot, name = python_idname(idname).partition(".")
    return getattr(getattr(bpy.ops, module), name)


def reopen_ramp_dialog(changes: dict[str, Any] | None = None) -> bool:
    """Vuelve a abrir el diálogo de la rampa recordado con lo que tenía y ``changes`` (la capa de la guía dibujada, su línea y sus revueltas). Sin
    nada recordado, de otro proyecto o de otra versión, o sin pantalla, no abre nada; dice si lo abrió. Un valor que ya no vale (una capa que ya
    no está) se deja: se abre solo con lo que vale."""
    found = remembered_dialog()
    manager = getattr(bpy.context, "window_manager", None)
    if not found or not found["order"] or not _has_screen(manager):
        return False
    order = _order_of(found["order"])
    for values in ({**found["values"], **(changes or {})}, dict(changes or {})):
        try:
            order("INVOKE_DEFAULT", **values)
            return True
        except (TypeError, ValueError, RuntimeError):
            LOGGER.info("El diálogo de la rampa no vuelve con todo lo que tenía", exc_info=True)
    return False


# --- Lo que se dibuja ------------------------------------------------------------------------------------------------------------------


def vertex_labels(points: list[np.ndarray], marks: set[int]) -> list[tuple[str, np.ndarray, bool]]:
    """El rótulo de cada vértice de la guía que se dibuja: su número (desde 1) y, si es una revuelta, «4 · revuelta» (UI-31: el texto, además del
    rombo y el color); con su punto absoluto y si es revuelta."""
    found: list[tuple[str, np.ndarray, bool]] = []
    for index, point in enumerate(points, start=1):
        turned = index in marks
        text = tr("{vertex} · switchback", vertex=index) if turned else str(index)
        found.append((text, point, turned))
    return found


def status_text(count: int, marks: set[int], notice: str = "") -> str:
    """El texto de la barra de estado mientras se dibuja (UI-32): las teclas y lo que hay; ``notice``, lo último que pasó (un clic fuera de la
    superficie, una guía que no vale)."""
    keys = tr("Click: add a vertex · R: switchback at the last vertex · Backspace: remove the last · Enter: save · Esc: cancel")
    state = tr("{vertices} vertices, {switchbacks} switchbacks", vertices=count, switchbacks=len(marks))
    return " · ".join(part for part in (notice, state, keys) if part)


class _Drawing:
    """Lo que dibuja la orden en las Vistas 3D mientras dura (uno a la vez): los manejadores y los puntos de la guía."""

    def __init__(self) -> None:
        self.handles: list[Any] = []
        self.points: list[np.ndarray] = []
        self.marks: set[int] = set()

    def start(self, points: list[np.ndarray], marks: set[int]) -> None:
        self.stop()
        self.points, self.marks = points, marks
        space = bpy.types.SpaceView3D
        self.handles = [space.draw_handler_add(_draw_view, (), "WINDOW", "POST_VIEW"),
                        space.draw_handler_add(_draw_pixels, (), "WINDOW", "POST_PIXEL")]

    def stop(self) -> None:
        handles, self.handles = self.handles, []
        for handle in handles:
            bpy.types.SpaceView3D.draw_handler_remove(handle, "WINDOW")
        self.points, self.marks = [], set()

    @property
    def active(self) -> bool:
        return bool(self.handles)


DRAWING = _Drawing()


def _origin() -> GeoOrigin | None:
    georef = scene_georef.project_georeference()
    return None if georef is None else GeoOrigin(*georef.origin)


def _local(points: list[np.ndarray]) -> np.ndarray | None:
    origin = _origin()
    if origin is None or not points:
        return None
    lifted = np.array(points, dtype=np.float64) + np.array((0.0, 0.0, LIFT_M))
    return world_to_local(lifted, origin).astype(np.float32)


def _draw_view() -> None:
    """El manejador ``POST_VIEW``: la guía y sus vértices."""
    try:
        local = _local(DRAWING.points)
        if local is None:
            return
        region = bpy.context.region
        state = gpu.state.blend_get()
        gpu.state.blend_set("ALPHA")
        try:
            if len(local) > 1:
                shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
                shader.uniform_float("viewportSize", (float(region.width), float(region.height)))
                shader.uniform_float("lineWidth", LINE_PX * float(bpy.context.preferences.system.pixel_size))
                shader.uniform_float("color", GUIDE_COLOR)
                batch_for_shader(shader, "LINE_STRIP", {"pos": [tuple(p) for p in local]}).draw(shader)
            points = gpu.shader.from_builtin("POINT_UNIFORM_COLOR")
            gpu.state.point_size_set(POINT_PX * float(bpy.context.preferences.system.pixel_size))
            points.uniform_float("color", GUIDE_COLOR)
            batch_for_shader(points, "POINTS", {"pos": [tuple(p) for p in local]}).draw(points)
        finally:
            gpu.state.blend_set(state)
    except Exception:  # una traza por fotograma no ayuda a nadie
        LOGGER.debug("No se pudo dibujar la guía", exc_info=True)


def _draw_pixels() -> None:
    """El manejador ``POST_PIXEL``: el número de cada vértice y, en las revueltas, su rombo y su texto."""
    try:
        local = _local(DRAWING.points)
        if local is None:
            return
        context = bpy.context
        region, rv3d = context.region, context.region_data
        if region is None or rv3d is None:
            return
        scale = float(context.preferences.system.ui_scale)
        blf.size(0, FONT_PX * scale)
        diamonds: list[tuple[float, float, float]] = []
        for (text, _point, turned), spot in zip(vertex_labels(DRAWING.points, DRAWING.marks), local, strict=True):
            where = view3d_utils.location_3d_to_region_2d(region, rv3d, tuple(float(v) for v in spot))
            if where is None:
                continue
            x, y = float(where[0]), float(where[1])
            color = SWITCHBACK_COLOR if turned else GUIDE_COLOR
            blf.color(0, *color)
            blf.position(0, x + 8.0 * scale, y + 6.0 * scale, 0.0)
            blf.draw(0, text)
            if turned:
                arm = DIAMOND_PX * scale
                corners = [(x + arm, y), (x, y + arm), (x - arm, y), (x, y - arm)]
                for k in range(4):
                    diamonds += [(*corners[k], 0.0), (*corners[(k + 1) % 4], 0.0)]
        if diamonds:
            shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
            shader.uniform_float("viewportSize", (float(region.width), float(region.height)))
            shader.uniform_float("lineWidth", LINE_PX * float(context.preferences.system.pixel_size))
            shader.uniform_float("color", SWITCHBACK_COLOR)
            batch_for_shader(shader, "LINES", {"pos": diamonds}).draw(shader)
    except Exception:  # una traza por fotograma no ayuda a nadie
        LOGGER.debug("No se pudieron dibujar los números de la guía", exc_info=True)


def _redraw(context: Any, *, views: bool = True) -> None:
    """Marca para redibujar la barra de estado y, con ``views``, las Vistas 3D de la ventana de ``context``."""
    screen = getattr(getattr(context, "window", None), "screen", None)
    kinds = {"STATUSBAR", "VIEW_3D"} if views else {"STATUSBAR"}
    for area in getattr(screen, "areas", ()):
        if area.type in kinds:
            area.tag_redraw()


def _workspace_of(context: Any) -> Any:
    """El espacio de trabajo de ``context`` o, si no lo da (el de una ventana emergente, como el botón del diálogo de la rampa), el de su
    ventana; ``None`` sin ninguno."""
    workspace = getattr(context, "workspace", None)
    if workspace is None:
        workspace = getattr(getattr(context, "window", None), "workspace", None)
    return workspace


# --- La orden modal ---------------------------------------------------------------------------------------------------------------------


def view_ray(context: Any, event: Any) -> tuple[Any, Any] | None:
    """El rayo (origen y dirección, en locales) de la Vista 3D bajo el ratón de ``event``; ``None`` si el ratón no está sobre una. Aparte para
    que las pruebas lo sustituyan (en ``blender -b`` no hay regiones)."""
    screen = getattr(getattr(context, "window", None), "screen", None)
    x, y = int(event.mouse_x), int(event.mouse_y)
    for area in getattr(screen, "areas", ()):
        if area.type != "VIEW_3D":
            continue
        for region in area.regions:
            if region.type == "WINDOW" and region.x <= x < region.x + region.width and region.y <= y < region.y + region.height:
                rv3d = region.data
                coord = (x - region.x, y - region.y)
                return view3d_utils.region_2d_to_origin_3d(region, rv3d, coord), view3d_utils.region_2d_to_vector_3d(region, rv3d, coord)
    return None


def snapped_point(context: Any, event: Any) -> np.ndarray | None:
    """El punto **absoluto** (float64, X Y Z) donde el rayo de la vista bajo el ratón toca la superficie que se ve (``Scene.ray_cast``: lo que
    dibuja la escena, en locales, más el GeoOrigin entero); ``None`` si no toca ninguna o no hay proyecto."""
    ray = view_ray(context, event)
    origin = _origin()
    if ray is None or origin is None:
        return None
    hit, location, *_rest = context.scene.ray_cast(context.evaluated_depsgraph_get(), ray[0], ray[1])
    if not hit:
        return None
    return local_to_world(np.array(tuple(location), dtype=np.float64), origin)


def points_text(points: list[np.ndarray]) -> str:
    """Los vértices en planta como texto exacto («x y; x y»: cada número, su ``repr`` de float64) para pasarlos a «Guardar la guía dibujada…»."""
    return "; ".join(f"{float(p[0])!r} {float(p[1])!r}" for p in points)


def parse_points(text: str) -> np.ndarray:
    """Lo contrario de :func:`points_text`: ``(k, 2)`` absolutos float64."""
    rows = [[float(token) for token in part.split()] for part in str(text).split(";") if part.strip()]
    return np.array(rows, dtype=np.float64).reshape(-1, 2)


def _proposed_name() -> str:
    """El nombre propuesto de la capa (UI-03: deducido y a la vista): «GUÍA <nombre de la rampa>», o «GUÍA RAMPA» sin nombre."""
    name = str(remembered_dialog().get("values", {}).get("name", "")).strip()
    return tr("GUIDE {ramp}", ramp=name or tr("RAMP"))


def free_name(name: str) -> str:
    """``name`` o, si el proyecto ya tiene una capa con ese nombre, el primero libre con un número detrás («GUÍA RAMPA 2»): la propuesta no choca
    (la persona puede cambiarla). Sin proyecto o sin poder leerlo, ``name``."""
    from ...gis.messages import GisError
    from ...gis.provenance import FEATURES, dataset_name
    from ...gis.store import list_gis_datasets

    try:
        taken = {record.name for record in list_gis_datasets(SESSION.project)}
        candidate, number = name, 1
        while dataset_name(FEATURES, candidate) in taken:
            number += 1
            candidate = f"{name} {number}"
        return candidate
    except (GeoblenderError, GisError, sqlite3.Error, OSError, AttributeError):
        return name


class GEOBLENDER_OT_des_draw_pit_guide(bpy.types.Operator):
    """Draw the guide of the ramp in the 3D view: click to add vertices on the surface, R to mark a switchback, Backspace to remove the last vertex, Enter to save it as a layer of the project and Esc to cancel"""

    bl_idname = DRAW_GUIDE
    bl_label = "Draw the guide in the view…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    layer_name: StringProperty(  # type: ignore[valid-type]
        name="Name of the layer", description="Name proposed for the layer of the guide when it is saved (empty: «GUIDE» and the name of the ramp)",
        options=_HIDDEN)

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Con un proyecto en escritura (la guía se guarda en él); si no, desactivada con su causa (UI-13)."""
        reason = design_unavailable()
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Empieza el dibujo: los manejadores de la vista, el texto de la barra de estado y el modal. Nada se escribe hasta guardar."""
        self._points: list[np.ndarray] = []
        self._marks: set[int] = set()
        self._text = ""
        self._workspace = _workspace_of(context)  # lanzada desde el diálogo, el contexto de la ventana emergente no lo da: el de su ventana
        DRAWING.start(self._points, self._marks)
        self._status(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context: Any) -> set[str]:
        """Desde un guion no hay nada que dibujar: lo dice y no hace nada."""
        self.report({"ERROR"}, tr("The guide is drawn in the 3D view: launch «Draw the guide in the view…» from the dialog of the ramp"))
        return {"CANCELLED"}

    def _status(self, context: Any, notice: str = "") -> None:
        self._text = status_text(len(self._points), self._marks, notice)
        self._put(context)
        _redraw(context)

    def _put(self, context: Any) -> None:
        """Pone en la barra de estado el último texto (UI-32)."""
        workspace = _workspace_of(context)
        if workspace is not None:
            workspace.status_text_set(self._text)

    def _clear(self, context: Any) -> None:
        DRAWING.stop()
        workspace = self._workspace or _workspace_of(context)  # el de la ventana donde se puso el texto
        if workspace is not None:
            workspace.status_text_set(None)
        _redraw(context)

    def _switched(self, context: Any) -> bool:
        """Si la ventana ha cambiado de espacio de trabajo (conmutar a Blender, UI-17). Sin espacio de trabajo al empezar, el del primer evento
        es el del dibujo (no se cancela en falso)."""
        current = _workspace_of(context)
        if self._workspace is None:
            self._workspace = current
            return False
        return bool(current != self._workspace)  # por igualdad: dos lecturas del mismo dato de Blender son iguales

    def modal(self, context: Any, event: Any) -> set[str]:
        kind, value = getattr(event, "type", ""), getattr(event, "value", "")
        if self._switched(context):
            return self._cancel(context)
        if value != "PRESS":
            # La ventana emergente del diálogo, al cerrarse tras lanzar el dibujo, puede borrar la barra de estado: se vuelve a poner el
            # último texto (con su aviso) en cada evento que no es una tecla, como hacen las órdenes modales de Blender; sin redibujar la vista.
            self._put(context)
            _redraw(context, views=False)
            return {"PASS_THROUGH"}
        if kind in CANCEL_KEYS:
            return self._cancel(context)
        if kind in ADD_KEYS:
            point = snapped_point(context, event)
            if point is None:
                self._status(context, tr("There is no surface under the mouse: click on the surface of the pit"))
            else:
                self._points.append(point)
                self._status(context)
            return {"RUNNING_MODAL"}
        if kind in MARK_KEYS:
            self._mark(context)
            return {"RUNNING_MODAL"}
        if kind in UNDO_KEYS:
            if self._points:
                self._marks.discard(len(self._points))
                self._points.pop()
            self._status(context)
            return {"RUNNING_MODAL"}
        if kind in SAVE_KEYS:
            return self._finish(context)
        return {"PASS_THROUGH"}

    def _mark(self, context: Any) -> None:
        """``R``: marca (o desmarca) como revuelta el último vértice; el primero es el arranque y no puede serlo."""
        last = len(self._points)
        if last < 2:
            self._status(context, tr("The first vertex is the start of the ramp: a switchback is marked on a later vertex"))
            return
        if last in self._marks:
            self._marks.discard(last)
        else:
            self._marks.add(last)
        self._status(context)

    def _finish(self, context: Any) -> set[str]:
        """Intro: comprueba la guía; si vale, quita el dibujo y abre «Guardar la guía dibujada…»; si no, lo dice y el dibujo sigue (UI-09)."""
        from ...design import pit_guide_draw  # al usarlo: habilitar no carga el cálculo

        name = free_name(self.layer_name.strip() or _proposed_name())
        try:
            pit_guide_draw.check_drawn_guide(name, self._points if self._points else np.empty((0, 2)), sorted(self._marks))
        except GeoblenderError as exc:
            text = design_error_text(exc)
            self.report({"WARNING"}, text)
            self._status(context, text)
            return {"RUNNING_MODAL"}
        points, marks = points_text(self._points), pit_guide_draw.switchback_text(self._marks)
        self._clear(context)
        try:
            _order_of(SAVE_GUIDE)("INVOKE_DEFAULT", layer_name=name, points=points, switchbacks=marks)
        except RuntimeError:
            LOGGER.info("«Guardar la guía dibujada…» no se ha guardado", exc_info=True)  # ya lo dijo ella
        return {"FINISHED"}

    def _cancel(self, context: Any) -> set[str]:
        """Esc o conmutar: nada escrito, sin dibujo ni texto en la barra; vuelve el diálogo de la rampa como estaba (UI-16, UI-17)."""
        self._clear(context)
        self.report({"INFO"}, tr("Drawing of the guide cancelled: nothing has been saved"))
        if not self._switched(context):
            reopen_ramp_dialog()
        return {"CANCELLED"}

    def cancel(self, context: Any) -> None:
        """Blender cierra el modal desde fuera (otro fichero, quitar la extensión): sin dibujo ni texto en la barra."""
        self._clear(context)


class GEOBLENDER_OT_des_save_pit_guide(DesignCommandAware, ProvenanceAwareOperator, bpy.types.Operator):
    """Save the guide drawn in the view as a layer of lines of the project, with the name you give it, and choose it in the dialog of the ramp"""

    bl_idname = SAVE_GUIDE
    bl_label = "Save the drawn guide…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}
    provenance_op_type = provenance.DRAW_PIT_GUIDE

    layer_name: StringProperty(  # type: ignore[valid-type]
        name="Name of the layer", description="Name of the new layer of lines of the project with the guide, such as GUIA_RAMPA_ESTE", options=_FIELD)
    points: StringProperty(  # type: ignore[valid-type]
        name="Vertices", description="Vertices of the guide in plan, absolute coordinates in metres", options=_HIDDEN)
    switchbacks: StringProperty(  # type: ignore[valid-type]
        name="Switchback vertices", description="Numbers of the vertices of the guide marked as switchbacks, such as «4 7»", options=_HIDDEN)

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El diálogo que pide el nombre de la capa (con uno propuesto). Nada se escribe hasta guardar."""
        self.provenance_dialog = True
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=tr("Save the drawn guide"),
                                                          confirm_text=tr("Save the guide"))

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "layer_name", text=tr("Name of the layer"), translate=False)
        count = len(parse_points(self.points))
        marks = self.switchbacks.split()
        if marks:
            layout.label(text=tr("{vertices} vertices; switchbacks at vertices {switchbacks}", vertices=count, switchbacks=", ".join(marks)),
                         translate=False)
        else:
            layout.label(text=tr("{vertices} vertices, without switchbacks", vertices=count), translate=False)

    def execute(self, context: Any) -> set[str]:
        """Guarda la guía con ``design.pit_guide_draw.save_drawn_guide`` (operación de proyecto ``des.draw_pit_guide``, una transacción): todo se
        mira antes (el nombre, que no lo tenga otra capa, la guía); si algo falla, nada queda escrito. Después, la lista de capas de líneas al
        día y el diálogo de la rampa de nuevo, con la capa elegida, su línea y las revueltas."""
        from ...design import pit_guide_draw  # al usarlo: habilitar no carga el cálculo
        from .des_pit import refresh_ramp_choices

        ready = ensure_ready(self.provenance_op_type, [], report=self.report, dialog=getattr(self, "provenance_dialog", False))
        if ready is None:
            return {"CANCELLED"}
        project = SESSION.project
        marks = [int(token) for token in self.switchbacks.split()]
        try:
            saved = pit_guide_draw.save_drawn_guide(project, self.layer_name, parse_points(self.points), marks)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, design_error_text(exc))
            if _has_screen(getattr(context, "window_manager", None)):  # lo dibujado no se pierde: el diálogo vuelve para cambiar el nombre (UI-14)
                bpy.app.timers.register(self._again(self.layer_name, self.points, self.switchbacks), first_interval=0.0)
            return {"CANCELLED"}
        undo_watch.record(UndoKind.OPERATION, self.provenance_op_type)
        try:
            refresh_ramp_choices(project)
        except (GeoblenderError, sqlite3.Error, OSError):
            LOGGER.warning("No se pudo volver a leer la lista de capas de líneas", exc_info=True)
        changes = {"guide_layer": saved.layer, "guide_feature": saved.name}
        if saved.switchbacks:
            changes["switchbacks"] = pit_guide_draw.switchback_text(saved.switchbacks)
        reopen_ramp_dialog(changes)
        self.report({"INFO"}, tr("Guide «{name}» saved as a layer of the project with {vertices} vertices: it is chosen in the dialog of the ramp",
                                 name=saved.name, vertices=format_number(saved.vertices, 0)))
        return {"FINISHED"}

    @staticmethod
    def _again(name: str, points: str, switchbacks: str) -> Any:
        """El temporizador de un disparo que vuelve a abrir este diálogo con lo dibujado (tras un rechazo: otro nombre)."""

        def run() -> None:
            try:
                _order_of(SAVE_GUIDE)("INVOKE_DEFAULT", layer_name=name, points=points, switchbacks=switchbacks)
            except RuntimeError:
                LOGGER.info("«Guardar la guía dibujada…» no vuelve", exc_info=True)

        return run

    def cancel(self, context: Any) -> None:
        """Cancelar o Esc: nada escrito; vuelve el diálogo de la rampa como estaba (UI-16)."""
        reopen_ramp_dialog()


classes: tuple[type, ...] = (GEOBLENDER_OT_des_draw_pit_guide, GEOBLENDER_OT_des_save_pit_guide)

__all__ = ["DRAW_GUIDE", "DRAWING", "GEOBLENDER_OT_des_draw_pit_guide", "GEOBLENDER_OT_des_save_pit_guide", "SAVE_GUIDE", "classes", "dialog_names", "parse_points",
           "points_text", "python_idname", "remember_ramp_dialog", "remembered_dialog", "reopen_ramp_dialog", "snapped_point", "status_text", "vertex_labels",
           "view_ray"]
