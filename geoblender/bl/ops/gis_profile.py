# SPDX-License-Identifier: GPL-3.0-or-later
"""La herramienta de perfil de superficies (spec 028, T09 y T10; HU-028-1; RF-028-10, RF-028-11, RF-028-25; plan 028 §5.5, P-1, P-2
y P-3; UI-04, UI-07, UI-11, UI-14, UI-16, UI-17, UI-18).

«Perfil de superficies» (:class:`GEOBLENDER_OT_gis_draw_profile`, ``geoblender.gis_draw_profile``, Mayús+Alt+P) es una orden
**modal**:

- **Al abrirla** pide las superficies: una lista (UI-04) con el nombre, la versión y el estado de cada una
  (``reserves.surfaces.profile_surfaces``), con las de la versión activa propuestas (las vigentes u obsoletas del proyecto y de la
  versión; las congeladas, en la lista sin marcar). Al aceptarla comprueba que van en el mismo CRS y datum (RF-028-02), activa la
  disposición «Geoblender · Diseño y perfil» si no lo está (:func:`open_layout`; el cambio es diferido) y usa **su segunda Vista 3D**
  para el alzado (:func:`elevation_area`, ``bl.draw.profile``).
- **Clic** sobre la planta añade un vértice (el punto de lo que se ve bajo el ratón o, sin nada, el del plano de cota del GeoOrigin),
  **Retroceso** quita el último y **``L``** toma como traza la línea de una capa de líneas del proyecto que hay bajo el ratón
  (``gis.profiles.nearest_line``). Con cada cambio la traza se valida (``gis.profiles.validate_trace``) y el alzado se actualiza
  muestreando **en proceso** (P-1): las rejillas se leen **por ventana** —la caja de la traza más una celda,
  ``gis.profiles.trace_window``— y se guardan **por su hash** en :data:`CACHE` mientras la herramienta está abierta (P-2): una ventana
  que ya cubre la traza no se vuelve a leer, y una mayor sustituye a la anterior. La traza provisional se dibuja en la planta en
  **coordenadas locales** (ADR-0005) y el alzado lleva «Perfil provisional (sin guardar)» en su leyenda y en la barra de estado (UI-14).
- **El cursor sobre el alzado** (T10; RF-028-11): al mover el ratón por la región del alzado (:func:`elevation_point`), ``bl.draw.profile.hover``
  dice la abscisa, X, Y y la cota de cada superficie en ese punto, y la planta lleva su **marca** sobre la traza (``TRACE.mark``). Los dos
  se quitan al salir del alzado, al cambiar la traza y al cerrar, y **nunca** entran en el perfil, en lo guardado ni en lo exportado
  (RF-028-11): la orden solo pasa el píxel; la abscisa y las cotas son del dominio.
- **Nada se escribe en el proyecto** (RF-028-10, UI-18): la traza dibujada no es una capa (P-3) y guardar es «Guardar perfil» (T11).
  Intro comprueba la traza y, hasta que esa orden exista, lo dice sin escribir nada; la herramienta sigue.
- **Esc** quita la traza, el alzado, el texto de la barra y la caché, y vuelve a la disposición de antes si la orden la cambió
  (UI-16). **Conmutar a Blender** (Ctrl+F10: el aviso de ``bl.ui.switcher`` o otro espacio de trabajo en la ventana) y **cambiar de
  proyecto** lo quitan igual, sin tocar la disposición (UI-11, UI-17). Al desactivar Geoblender, :func:`unregister`.

En ``blender -b`` no hay regiones ni se aplica un cambio de espacio de trabajo: las pruebas sustituyen :func:`view_ray`,
:func:`pick_tolerance_m`, :func:`open_layout`, :func:`elevation_area` y :func:`restore_layout` (y :func:`elevation_point`). El cálculo se importa al usarlo:
habilitar no carga ni el muestreo ni el alzado.
"""

from __future__ import annotations

import logging
import math
import sqlite3
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import bpy
import gpu
import numpy as np
from bpy.props import CollectionProperty, FloatProperty
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader

from ...core.errors import GeoblenderError
from ...core.georef import GeoOrigin, local_to_world, world_to_local
from ...core.i18n import tr
from ..props.gis import GEOBLENDER_PG_gis_profile_surface
from ..scene import georef as scene_georef
from ..scene import project_session
from ..scene import versions as scene_versions
from ..ui import gate, switcher
from ..ui.constraint_panels import layer_label
from .core_provenance import error_text
from .gis import open_reason

if TYPE_CHECKING:
    from ...gis.profiles import Profile
    from ...gis.raster import Raster
    from ...reserves.surfaces import ProfileSurface

LOGGER = logging.getLogger("geoblender.bl.ops")
TRANSLATION_CONTEXT = "Geoblender"
DIALOG_WIDTH = 520
DRAW_PROFILE = "geoblender.gis_draw_profile"
"""La orden «Perfil de superficies» del catálogo (Topografía ▸ Perfiles; acceso rápido «Perfil»; Mayús+Alt+P)."""
LAYOUT = "DESIGN_PROFILE"
"""La disposición del alzado: «Geoblender · Diseño y perfil» (``layouts.toml``); su segunda Vista 3D es la del alzado."""
ADD_KEYS = ("LEFTMOUSE",)
LINE_KEYS = ("L",)
UNDO_KEYS = ("BACK_SPACE",)
SAVE_KEYS = ("RET", "NUMPAD_ENTER")
CANCEL_KEYS = ("ESC",)
MOVE_KEYS = ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE")
"""Las teclas (plan 028 §5.5): clic añade, ``L`` toma una línea, Retroceso quita el último, Intro guarda y Esc cancela."""
PICK_PX = 12.0
"""Lo que puede distar del ratón (px a la escala 1) la línea que toma ``L``."""
PICK_FALLBACK_M = 10.0
"""Esa distancia en metros cuando la vista no la da."""
TRACE_COLOR = (1.0, 0.85, 0.25, 1.0)
LINE_PX = 2.0
POINT_PX = 7.0
LIFT_M = 0.05
"""Lo que se levanta la traza sobre las superficies (m) para que no la tapen."""
MARK_COLOR = (1.0, 1.0, 1.0, 1.0)
MARK_PX = 11.0
"""La marca en planta del cursor sobre el alzado (RF-028-11): un punto blanco mayor que los vértices."""
_FIELD = {"SKIP_SAVE"}
_PROPOSED = frozenset({"current", "stale"})
"""Los estados de una superficie que la lista propone marcada (las congeladas y las que faltan, sin marcar)."""


def current_project() -> Any:
    """El proyecto abierto (aparte para que las pruebas lo sustituyan)."""
    return project_session.current()


# --- La caché de rejillas (P-2) ----------------------------------------------------------------------------------------------------


@dataclass
class _Entry:
    path: Any
    grid: Any
    crs: Any
    vertical: Any
    rows: slice
    cols: slice
    raster: Raster


class GridCache:
    """Las rejillas de las superficies del perfil leídas por ventana, por el hash de su contenido (plan 028 P-2): solo mientras la
    herramienta está abierta (:meth:`clear` al cerrarla: sin memoria retenida, RNF-028-07). Una entrada cuya ventana cubre la de la
    traza se usa tal cual; si no, se lee la que cubre las dos y sustituye a la anterior."""

    def __init__(self) -> None:
        self._items: dict[str, _Entry] = {}

    def __len__(self) -> int:
        return len(self._items)

    def entries(self) -> list[Raster]:
        """Las rejillas guardadas (para las pruebas)."""
        return [entry.raster for entry in self._items.values()]

    def clear(self) -> None:
        self._items.clear()

    def rasters(self, project: Any, chosen: list[ProfileSurface], version_uid: str, low: np.ndarray, high: np.ndarray,
                ) -> list[tuple[str, Raster]]:
        """Cada superficie de ``chosen`` (con su nombre visible) en la ventana de la caja ``low``–``high`` (absolutas) más una celda."""
        from ...gis.profiles import trace_window
        from ...reserves.surfaces import surface_source

        found: list[tuple[str, Raster]] = []
        for surface in chosen:
            key = surface.content_sha256 or surface.uid
            entry = self._items.get(key)
            if entry is None:
                source = surface_source(project, surface.ref, version_uid=version_uid)
                header = source.header
                entry = _Entry(source.path, header.grid, header.crs, header.vertical, slice(0, 0), slice(0, 0), None)  # type: ignore[arg-type]
            rows, cols = trace_window(entry.grid, low, high)
            if entry.raster is None or not (_covers(entry.rows, rows) and _covers(entry.cols, cols)):
                if entry.raster is not None:
                    rows, cols = _union(entry.rows, rows), _union(entry.cols, cols)
                entry.rows, entry.cols, entry.raster = rows, cols, _read_window(entry, rows, cols)
                self._items[key] = entry
            found.append((surface.shown, entry.raster))
        return found


def _covers(have: slice, want: slice) -> bool:
    return have.start <= want.start and want.stop <= have.stop


def _union(a: slice, b: slice) -> slice:
    return slice(min(a.start, b.start), max(a.stop, b.stop))


def _read_window(entry: _Entry, rows: slice, cols: slice) -> Raster:
    """Las celdas de la ventana del GeoTIFF de ``entry``, como una rejilla con su sitio (``gis.geotiff.reader.read_window``)."""
    from ...gis.geotiff.reader import read_header, read_window
    from ...gis.grid import Grid
    from ...gis.raster import Raster

    with entry.path.open("rb") as stream:
        header = read_header(stream, entry.path.stat().st_size, entry.path.name)
        values = read_window(stream, header, (rows.start, rows.stop), (cols.start, cols.stop))
    grid = entry.grid
    window = Grid(grid.west + cols.start * grid.dx, grid.north - rows.start * grid.dy, grid.dx, grid.dy, cols.stop - cols.start,
                  rows.stop - rows.start)
    return Raster(window, values, entry.crs, entry.vertical)


CACHE = GridCache()


# --- La traza en planta ---------------------------------------------------------------------------------------------------------------


class _TraceDrawing:
    """La traza provisional en las Vistas 3D (``POST_VIEW``, en locales float32 calculadas en float64; ADR-0005): uno a la vez."""

    def __init__(self) -> None:
        self.handle: Any = None
        self.local: np.ndarray | None = None
        self.mark: np.ndarray | None = None

    def start(self) -> None:
        if self.handle is None:
            self.handle = bpy.types.SpaceView3D.draw_handler_add(_draw_trace, (), "WINDOW", "POST_VIEW")

    def set(self, points: np.ndarray | None) -> None:
        """``points``: los vértices ``(k, 3)`` absolutos (float64); ``None`` o vacío, nada."""
        origin = _origin()
        if points is None or not len(points) or origin is None:
            self.local = None
            return
        lifted = np.asarray(points, dtype=np.float64) + np.array((0.0, 0.0, LIFT_M))
        self.local = world_to_local(lifted, origin).astype(np.float32)

    def mark_at(self, point: np.ndarray | None) -> bool:
        """La marca del cursor en el punto absoluto ``point`` (X, Y, Z en float64) o ninguna (``None``); si cambió."""
        origin = _origin()
        if point is None or origin is None:
            changed, self.mark = self.mark is not None, None
            return changed
        lifted = np.asarray(point, dtype=np.float64).reshape(1, 3) + np.array((0.0, 0.0, LIFT_M))
        self.mark = world_to_local(lifted, origin).astype(np.float32)[0]
        return True

    def stop(self) -> None:
        handle, self.handle = self.handle, None
        if handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(handle, "WINDOW")
        self.local = None
        self.mark = None

    @property
    def active(self) -> bool:
        return self.handle is not None


TRACE = _TraceDrawing()


def _origin() -> GeoOrigin | None:
    georef = scene_georef.project_georeference()
    return None if georef is None else GeoOrigin(*georef.origin)


def _draw_trace() -> None:
    """El manejador ``POST_VIEW``: la traza, sus vértices y la marca del cursor."""
    try:
        local, mark = TRACE.local, TRACE.mark
        if local is None:
            return
        region = bpy.context.region
        state = gpu.state.blend_get()
        gpu.state.blend_set("ALPHA")
        try:
            size = float(bpy.context.preferences.system.pixel_size)
            if len(local) > 1:
                shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
                shader.uniform_float("viewportSize", (float(region.width), float(region.height)))
                shader.uniform_float("lineWidth", LINE_PX * size)
                shader.uniform_float("color", TRACE_COLOR)
                batch_for_shader(shader, "LINE_STRIP", {"pos": [tuple(p) for p in local]}).draw(shader)
            points = gpu.shader.from_builtin("POINT_UNIFORM_COLOR")
            gpu.state.point_size_set(POINT_PX * size)
            points.uniform_float("color", TRACE_COLOR)
            batch_for_shader(points, "POINTS", {"pos": [tuple(p) for p in local]}).draw(points)
            if mark is not None:
                gpu.state.point_size_set(MARK_PX * size)
                points.uniform_float("color", MARK_COLOR)
                batch_for_shader(points, "POINTS", {"pos": [tuple(mark)]}).draw(points)
        finally:
            gpu.state.blend_set(state)
    except Exception:  # una traza por fotograma no ayuda a nadie
        LOGGER.debug("No se pudo dibujar la traza del perfil", exc_info=True)


# --- La disposición, las áreas y el ratón (sustituibles en las pruebas) ----------------------------------------------------------------


def _workspace_of(context: Any) -> Any:
    workspace = getattr(context, "workspace", None)
    if workspace is None:
        workspace = getattr(getattr(context, "window", None), "workspace", None)
    return workspace


def open_layout(context: Any) -> tuple[str, str | None]:
    """Activa «Geoblender · Diseño y perfil» en la ventana de ``context`` si no lo está (diferido, ``bl.ui.layouts.activate_layout``).
    Devuelve el nombre de su espacio de trabajo y el del anterior si hubo que cambiarlo (``None`` si ya estaba o sin ventana)."""
    from ..ui import layouts

    current = _workspace_of(context)
    item = layouts.spec(LAYOUT)
    window = getattr(context, "window", None)
    if item is None or window is None:
        return getattr(current, "name", ""), None
    if current is not None and current.name == item.workspace:
        return item.workspace, None
    name, _appended = layouts.activate_layout(window, LAYOUT)
    return name, getattr(current, "name", None)


def elevation_area(context: Any, workspace: str) -> Any:
    """La segunda Vista 3D de la pantalla de ``context`` si su espacio de trabajo es ``workspace`` (el del alzado); si no, ``None``."""
    window = getattr(context, "window", None)
    current = _workspace_of(context)
    if window is None or current is None or current.name != workspace:
        return None
    views = [area for area in window.screen.areas if area.type == "VIEW_3D"]
    return views[1] if len(views) > 1 else None


def restore_layout(context: Any, name: str) -> None:
    """Vuelve la ventana de ``context`` al espacio de trabajo ``name`` (diferido, ``bl.ui.switcher.activate``); si ya no está, nada."""
    window = getattr(context, "window", None)
    workspace = bpy.data.workspaces.get(name)
    if window is not None and workspace is not None:
        switcher.activate(window, workspace)


def elevation_point(context: Any, event: Any, area: Any) -> tuple[float, float] | None:
    """El ratón en píxeles de la región ``WINDOW`` de ``area`` (el alzado); ``None`` si no está sobre ella."""
    if area is None:
        return None
    x, y = int(event.mouse_x), int(event.mouse_y)
    for region in area.regions:
        if region.type == "WINDOW" and region.x <= x < region.x + region.width and region.y <= y < region.y + region.height:
            return float(x - region.x), float(y - region.y)
    return None


def _region_under(context: Any, event: Any, skip: int) -> tuple[Any, Any] | None:
    """La región de la Vista 3D bajo el ratón (no la del área ``skip``, el alzado) y el punto en ella."""
    screen = getattr(getattr(context, "window", None), "screen", None)
    x, y = int(event.mouse_x), int(event.mouse_y)
    for area in getattr(screen, "areas", ()):
        if area.type != "VIEW_3D" or area.as_pointer() == skip:
            continue
        for region in area.regions:
            if region.type == "WINDOW" and region.x <= x < region.x + region.width and region.y <= y < region.y + region.height:
                return region, (x - region.x, y - region.y)
    return None


def view_ray(context: Any, event: Any, skip: int = 0) -> tuple[Any, Any] | None:
    """El rayo (origen y dirección, en locales) de la planta bajo el ratón; ``None`` si el ratón no está sobre una Vista 3D que no sea
    el alzado (``skip``)."""
    found = _region_under(context, event, skip)
    if found is None:
        return None
    region, coord = found
    rv3d = region.data
    return view3d_utils.region_2d_to_origin_3d(region, rv3d, coord), view3d_utils.region_2d_to_vector_3d(region, rv3d, coord)


def pick_tolerance_m(context: Any, event: Any, skip: int = 0) -> float:
    """Lo que son :data:`PICK_PX` píxeles (a la escala de la interfaz) en metros en la vista bajo el ratón; sin ella, :data:`PICK_FALLBACK_M`."""
    found = _region_under(context, event, skip)
    if found is None:
        return PICK_FALLBACK_M
    region, (x, y) = found
    rv3d = region.data
    step = PICK_PX * float(context.preferences.system.ui_scale)
    depth = rv3d.view_location
    a = view3d_utils.region_2d_to_location_3d(region, rv3d, (x, y), depth)
    b = view3d_utils.region_2d_to_location_3d(region, rv3d, (x + step, y), depth)
    distance = float((a - b).length)
    return distance if distance > 0.0 else PICK_FALLBACK_M


def plan_point(context: Any, event: Any, skip: int = 0) -> np.ndarray | None:
    """El punto **absoluto** (float64, X e Y) bajo el ratón: donde el rayo de la vista toca lo que se ve (``Scene.ray_cast``) o, si no
    toca nada, el plano de la cota del GeoOrigin; ``None`` sin vista, sin proyecto o con un rayo horizontal."""
    ray = view_ray(context, event, skip)
    origin = _origin()
    if ray is None or origin is None:
        return None
    start, direction = np.array(tuple(ray[0]), dtype=np.float64), np.array(tuple(ray[1]), dtype=np.float64)
    hit, location, *_rest = context.scene.ray_cast(context.evaluated_depsgraph_get(), tuple(start), tuple(direction))
    if hit:
        local = np.array(tuple(location), dtype=np.float64)
    elif abs(direction[2]) > 1e-12:
        local = start + (-start[2] / direction[2]) * direction
    else:
        return None
    return local_to_world(local, origin)[:2].copy()


# --- Los textos ----------------------------------------------------------------------------------------------------------------------


def surface_detail(surface: ProfileSurface) -> str:
    """Lo que la lista dice de una superficie junto a su nombre: su versión («Del proyecto») y su estado («vigente»)."""
    version = surface.version or tr("Of the project")
    statuses = {"current": tr("current"), "frozen": tr("frozen"), "stale": tr("stale"), "missing": tr("missing"),
                "blocked": tr("blocked"), "damaged": tr("damaged")}
    status = statuses.get(str(surface.status), str(surface.status))
    return tr("{version} · {status}", version=version, status=status)


def status_text(count: int, length_m: float | None, *, source: str = "", notice: str = "") -> str:
    """El texto de la barra de estado mientras se dibuja (UI-14, UI-32): lo último que pasó, el perfil provisional con sus vértices y
    su longitud, la línea de la que sale y las teclas."""
    from ...core import magnitudes

    keys = tr("Click: add a vertex · L: take the line of a layer under the mouse · Backspace: remove the last · Enter: save · Esc: cancel")
    length = magnitudes.format("length", length_m) if length_m is not None else magnitudes.format("length", 0.0)
    state = tr("Provisional profile (not saved): {vertices} vertices, {length}", vertices=count, length=length)
    return " · ".join(part for part in (notice, state, source, keys) if part)


# --- La orden ----------------------------------------------------------------------------------------------------------------------------


_RUNNING: list[Any] = []
"""La orden abierta (una a la vez), para cerrarla al desactivar Geoblender."""


class GEOBLENDER_OT_gis_draw_profile(bpy.types.Operator):
    """Profile of the surfaces along a polyline: choose the surfaces, click in plan to add vertices (L takes the line of a layer, Backspace removes the last) and see the elevation in the second view of «Design and profile»; Esc closes it without saving anything"""

    bl_idname = DRAW_PROFILE
    bl_label = "Surface profile"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    surfaces: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_gis_profile_surface, name="Surfaces", description="Surfaces of the profile, with their version and status",
        options=_FIELD)
    step_m: FloatProperty(  # type: ignore[valid-type]
        name="Sampling step", description="Distance between stations in metres (0: the step of the finest grid chosen)", default=0.0,
        min=0.0, options=_FIELD)

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Con un proyecto abierto (también en solo lectura: no escribe) y en el modo Geoblender si se lanza desde una Vista 3D."""
        if not gate.poll(cls, context):
            return False
        reason = open_reason()
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    # --- Las superficies ---------------------------------------------------------------------------------------------------------

    def invoke(self, context: Any, event: Any) -> set[str]:
        """La lista de las superficies (las de la versión activa, propuestas) en un diálogo; al aceptarlo, :meth:`execute` empieza."""
        from ...reserves.surfaces import profile_surfaces

        project = current_project()
        if project is None:
            self.report({"ERROR"}, open_reason() or "")
            return {"CANCELLED"}
        version = scene_versions.active_version() or ""
        try:
            offered = profile_surfaces(project, version)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        if not offered:
            self.report({"ERROR"}, tr("There are no surfaces in the project or in the active version for a profile"))
            return {"CANCELLED"}
        self._offered = offered
        self.surfaces.clear()
        for surface in offered:
            row = self.surfaces.add()
            row.name, row.label, row.detail = surface.uid, surface.shown, surface_detail(surface)
            row.use = str(surface.status) in _PROPOSED and (not surface.version_uid or surface.version_uid == version)
        from ..ui import commands

        title = commands.text(commands.catalog().commands[DRAW_PROFILE].label)
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=title,
                                                          confirm_text=tr("Draw the trace"))

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.label(text=tr("Surfaces of the profile"), translate=False)
        column = layout.column(align=True)
        for row in self.surfaces:
            line = column.row()
            line.prop(row, "use", text=row.label, translate=False)
            line.label(text=row.detail, translate=False)

    def execute(self, context: Any) -> set[str]:
        """Empieza el dibujo con las superficies marcadas: comprueba su CRS y su datum, abre la disposición del alzado, pone la traza y el
        texto de la barra y el modal. Nada se escribe en el proyecto."""
        from ...reserves.surfaces import check_profile_references, profile_surfaces

        project = current_project()
        if project is None:
            self.report({"ERROR"}, open_reason() or "")
            return {"CANCELLED"}
        wanted = [row.name for row in self.surfaces if row.use]
        if not wanted:
            self.report({"ERROR"}, tr("Choose at least one surface for the profile"))
            return {"CANCELLED"}
        version = scene_versions.active_version() or ""
        try:
            offered = getattr(self, "_offered", None) or profile_surfaces(project, version)
            by_uid = {surface.uid: surface for surface in offered}
            chosen = [by_uid[uid] for uid in wanted if uid in by_uid]
            check_profile_references(chosen)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        if not chosen:
            self.report({"ERROR"}, tr("Choose at least one surface for the profile"))
            return {"CANCELLED"}
        close_all()
        self._project, self._version, self._chosen = project, version, chosen
        self._points: list[np.ndarray] = []
        self._source: tuple[str, int] | None = None
        self._source_text = ""
        self._profile: Profile | None = None
        self._notice = ""
        self._ended = False
        self._area: Any = None
        self._text = ""
        self._text_on: Any = None
        self._target, self._previous = open_layout(context)
        self._arrived = False
        self._hook = self._abort
        switcher.add_blender_hook(self._hook)
        _RUNNING.append(self)
        TRACE.start()
        self._find_area(context)
        self._status(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    # --- El modal ---------------------------------------------------------------------------------------------------------------------

    def modal(self, context: Any, event: Any) -> set[str]:
        if self._ended:
            return {"CANCELLED"}
        if self._left(context):
            return self._cancel(context, restore=False)
        if self._area is None and self._find_area(context):
            self._show()
        kind, value = getattr(event, "type", ""), getattr(event, "value", "")
        if kind in MOVE_KEYS:
            self._hover(context, event)
        if value != "PRESS":
            self._put(context)
            return {"PASS_THROUGH"}
        if kind in CANCEL_KEYS:
            return self._cancel(context, restore=True)
        if kind in ADD_KEYS:
            point = plan_point(context, event, self._skip())
            if point is None:
                return {"PASS_THROUGH"}  # fuera de la planta: la cabecera, los menús y el alzado siguen
            self._points.append(point)
            self._source, self._source_text = None, ""
            self._update(context)
            return {"RUNNING_MODAL"}
        if kind in LINE_KEYS:
            self._take_line(context, event)
            return {"RUNNING_MODAL"}
        if kind in UNDO_KEYS:
            if self._points:
                self._points.pop()
                self._source, self._source_text = None, ""
            self._update(context)
            return {"RUNNING_MODAL"}
        if kind in SAVE_KEYS:
            self._finish(context)
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    def _skip(self) -> int:
        return int(self._area.as_pointer()) if self._area is not None else 0

    def _left(self, context: Any) -> bool:
        """Si hay que cerrar sin más: otro proyecto, o la ventana ya no está en la disposición del alzado (conmutar a Blender u otra
        disposición; UI-17). Mientras se aplica el cambio a esa disposición, el espacio de antes no cuenta."""
        if current_project() is not self._project:
            return True
        name = getattr(_workspace_of(context), "name", None)
        if name is None or name == self._target:
            self._arrived = self._arrived or name == self._target
            return False
        return self._arrived or name != self._previous

    def _find_area(self, context: Any) -> bool:
        self._area = elevation_area(context, self._target)
        return self._area is not None

    def _hover(self, context: Any, event: Any) -> None:
        """El cursor sobre el alzado (RF-028-11): lo que dice (``bl.draw.profile.hover``, desde el píxel) y su marca en planta; fuera del
        alzado o sin perfil, ninguno. Nada de esto toca el perfil."""
        found = None
        if self._profile is not None and self._area is not None:
            from ..draw import profile as drawn

            found = drawn.hover(elevation_point(context, event, self._area))
        if self._mark(found):
            _redraw(context)

    def _mark(self, found: Any) -> bool:
        """La marca en planta de ``found`` (un ``gis.profiles.Probe``) a la cota de la primera superficie que la tiene (o la del
        GeoOrigin); ``None``, ninguna. Si cambió."""
        if found is None:
            return TRACE.mark_at(None)
        origin = _origin()
        z = next((value for value in found.z if math.isfinite(value)), float(origin.z0) if origin is not None else 0.0)
        return TRACE.mark_at(np.array((found.x, found.y, z), dtype=np.float64))

    def _take_line(self, context: Any, event: Any) -> None:
        """``L``: la línea de una capa de líneas del proyecto bajo el ratón pasa a ser la traza (sus vértices, su capa y su número)."""
        point = plan_point(context, event, self._skip())
        found = None if point is None else self._line_at(point, pick_tolerance_m(context, event, self._skip()))
        if found is None:
            self._status(context, tr("There is no line of a layer under the mouse: point at one and press L"))
            return
        layer, label, fid, name, line = found
        self._points = [np.array(p, dtype=np.float64) for p in line]
        self._source = (layer, fid)
        self._source_text = tr("line «{line}» of «{layer}»", line=name, layer=label)
        self._update(context)

    def _line_at(self, point: np.ndarray, tolerance: float) -> tuple[str, str, int, str, np.ndarray] | None:
        """La línea de una capa de líneas del proyecto más cercana a ``point`` (a ``tolerance`` m o menos): su capa, el nombre de la capa,
        su número, su nombre y sus vértices (de una sola parte)."""
        from ...gis import provenance as gis_provenance
        from ...gis import store as gis_store
        from ...gis.profiles import nearest_line

        candidates: list[tuple[str, str, int, str, np.ndarray]] = []
        try:
            for record in gis_store.list_gis_datasets(self._project, families=(gis_provenance.FEATURES,)):
                layer = gis_store.load_features(self._project, record)
                if getattr(layer, "kind", "") != "line":
                    continue
                names = next((values for column, values in layer.values.items() if column.lower() in ("nombre", "name")), None)
                for index, (fid, parts) in enumerate(zip(layer.fids, layer.parts, strict=True)):
                    if len(parts) != 1:
                        continue
                    name = str(names[index]) if names is not None and names[index] else str(fid)
                    candidates.append((record.name, layer_label(record.name), int(fid), name, np.asarray(parts[0][0], dtype=np.float64)))
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudieron leer las capas de líneas para la traza del perfil", exc_info=True)
        index = nearest_line([candidate[4] for candidate in candidates], point, tolerance)
        return None if index is None else candidates[index]

    def _update(self, context: Any) -> None:
        """Valida la traza y, si vale, muestrea el perfil en proceso (P-1) con la caché por ventana (P-2) y actualiza el alzado y la planta."""
        from ...gis.profiles import sample_profile, stations, validate_trace

        self._profile = None
        notice = ""
        if len(self._points) >= 2:
            trace = np.array(self._points, dtype=np.float64)
            layer, line = (layer_label(self._source[0]), self._source[1]) if self._source is not None else (tr("Drawn trace"), 1)
            rejection = validate_trace(trace, self._project.record.window, layer=layer, line=line)
            if rejection is not None:
                notice = rejection.reason
            else:
                try:
                    named = CACHE.rasters(self._project, self._chosen, self._version, trace.min(axis=0), trace.max(axis=0))
                    step = float(self.step_m) if self.step_m > 0.0 else min(min(r.grid.dx, r.grid.dy) for _name, r in named)
                    self._profile = sample_profile(stations(trace, step), named)
                except (GeoblenderError, sqlite3.Error, OSError) as exc:
                    notice = error_text(exc) if isinstance(exc, GeoblenderError) else str(exc)
                    LOGGER.warning("No se pudo muestrear el perfil", exc_info=True)
        self._mark(None)
        self._show()
        self._plan()
        self._status(context, notice)

    def _show(self) -> None:
        """El alzado del perfil en su área, con la marca de provisional (UI-14); sin perfil o sin área, ninguno."""
        if self._profile is None or self._area is None:
            _hide_elevation()
            return
        from ..draw import profile as drawn

        drawn.show(self._profile, self._area, note=tr("Provisional profile (not saved)"))

    def _plan(self) -> None:
        """La traza en planta: los vértices con la cota de la primera superficie que la tiene en ellos (o la del GeoOrigin)."""
        if not self._points:
            TRACE.set(None)
            return
        origin = _origin()
        z = np.full(len(self._points), float(origin.z0) if origin is not None else 0.0)
        profile = self._profile
        if profile is not None:
            at = np.asarray(profile.stations.vertex, dtype=bool)
            for row in np.asarray(profile.z, dtype=np.float64)[::-1]:
                values = row[at]
                if len(values) == len(z):
                    z = np.where(np.isfinite(values), values, z)
        TRACE.set(np.column_stack((np.array(self._points, dtype=np.float64), z)))

    def _length(self) -> float | None:
        if len(self._points) < 2:
            return None
        trace = np.array(self._points, dtype=np.float64)
        return float(np.sum(np.hypot(*np.diff(trace, axis=0).T)))

    def _status(self, context: Any, notice: str = "") -> None:
        self._text = status_text(len(self._points), self._length(), source=self._source_text, notice=notice)
        self._put(context)
        _redraw(context)

    def _put(self, context: Any) -> None:
        """Pone en la barra de estado el último texto (UI-32) y recuerda dónde, para quitarlo al cerrar."""
        workspace = _workspace_of(context)
        if workspace is not None:
            workspace.status_text_set(self._text)
            self._text_on = workspace

    def _finish(self, context: Any) -> None:
        """Intro: comprueba la traza; guardar es «Guardar perfil» (spec 028, T11), que la herramienta abrirá aquí. Nada se escribe."""
        if len(self._points) < 2:
            self._status(context, tr("A profile needs at least two vertices"))
            return
        if self._profile is None:
            self._status(context, tr("The trace is not valid: change it before saving"))
            return
        self._status(context, tr("Saving the profile is not available yet: Esc discards it"))

    # --- Cerrar ---------------------------------------------------------------------------------------------------------------------

    def _clear(self, context: Any) -> None:
        """Quita la traza, el alzado, el texto de la barra, el aviso del conmutador y la caché (sin memoria retenida)."""
        switcher.remove_blender_hook(getattr(self, "_hook", None))
        if self in _RUNNING:
            _RUNNING.remove(self)
        TRACE.stop()
        _hide_elevation()
        CACHE.clear()
        self._profile = None
        for workspace in {id(item): item for item in (getattr(self, "_text_on", None), _workspace_of(context)) if item is not None}.values():
            try:
                workspace.status_text_set(None)
            except ReferenceError:  # el espacio de trabajo ya no está
                pass
        if context is not None:
            _redraw(context)

    def _abort(self) -> None:
        """El aviso de ``bl.ui.switcher`` al conmutar a Blender (UI-17): se quita todo en el acto; el siguiente evento cierra el modal."""
        self._ended = True
        self._clear(None)

    def _cancel(self, context: Any, *, restore: bool) -> set[str]:
        """Esc, conmutar o cambiar de proyecto: nada escrito, sin traza, alzado ni texto en la barra (UI-16, UI-17); con Esc, la
        disposición de antes si la orden la cambió."""
        self._clear(context)
        self.report({"INFO"}, tr("Profile closed: nothing has been saved"))
        if restore and self._previous and self._previous != self._target:
            restore_layout(context, self._previous)
        return {"CANCELLED"}

    def cancel(self, context: Any) -> None:
        """Blender cierra el modal desde fuera (otro fichero, quitar la extensión): sin traza, alzado ni texto en la barra."""
        self._clear(context)


def _drawn() -> set[str]:
    """``{"profile"}`` si el módulo del alzado ya está importado (no se importa solo para quitarlo)."""
    return {"profile"} if f"{__package__.rsplit('.', 1)[0]}.draw.profile" in sys.modules else set()


def _hide_elevation() -> None:
    if _drawn():
        from ..draw import profile as drawn

        drawn.hide()


def _redraw(context: Any) -> None:
    screen = getattr(getattr(context, "window", None), "screen", None)
    for area in getattr(screen, "areas", ()):
        if area.type in {"STATUSBAR", "VIEW_3D"}:
            area.tag_redraw()


def close_all() -> None:
    """Cierra la herramienta abierta, si la hay (sin traza, alzado, texto ni caché): al empezar otra y al desactivar Geoblender."""
    for running in list(_RUNNING):
        running._ended = True
        running._clear(None)
    TRACE.stop()
    _hide_elevation()
    CACHE.clear()


def unregister() -> None:
    """Al desactivar Geoblender: nada de la herramienta queda (principio 8)."""
    close_all()


classes: tuple[type, ...] = (GEOBLENDER_OT_gis_draw_profile,)

__all__ = ["CACHE", "DRAW_PROFILE", "GEOBLENDER_OT_gis_draw_profile", "GridCache", "TRACE", "classes",
           "close_all", "current_project", "elevation_area", "elevation_point", "open_layout", "pick_tolerance_m", "plan_point", "restore_layout", "status_text",
           "surface_detail", "unregister", "view_ray"]
