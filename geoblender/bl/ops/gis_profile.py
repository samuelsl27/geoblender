# SPDX-License-Identifier: GPL-3.0-or-later
"""La herramienta de perfil de superficies, guardar y abrir un perfil (spec 028, T09 a T11; HU-028-1; RF-028-05, RF-028-06, RF-028-09,
RF-028-10, RF-028-11, RF-028-25; plan 028 §5.5, P-1, P-2 y P-3; UI-04, UI-07, UI-11, UI-13, UI-14, UI-16, UI-17, UI-18).

«Perfil de superficies» (:class:`GEOBLENDER_OT_gis_draw_profile`, ``geoblender.gis_draw_profile``, Mayús+Alt+P) es una orden
**modal**:

- **Al abrirla** pide las superficies: una lista (UI-04) con el nombre para una persona de cada una (:func:`offered_surfaces`: el título de
  su dato o su nombre legible, nunca la clave interna; UI-06/08), agrupadas por su versión y su estado (``reserves.surfaces.profile_surfaces``:
  solo rejillas de cotas, sin la máscara de la 012), con la última selección de la sesión (:data:`CHOSEN`) o, sin ella, las de la versión
  activa y el terreno del que parten marcadas (``reserves.surfaces.proposed_profile_surfaces``; si no hay ninguna que proponer, ninguna, con
  el aviso de elegir; spec 028, T33); las no marcadas al abrirla, plegadas en «Otras superficies» (UI-01). Al aceptarla comprueba que van en el mismo CRS y datum (RF-028-02), activa la
  disposición «Geoblender · Diseño y perfil» si no lo está (:func:`open_layout`; el cambio es diferido) y usa **su segunda Vista 3D**
  para el alzado (:func:`elevation_area`, ``bl.draw.profile``), al que da su alto mínimo por la escala subiendo el borde con la planta
  (:func:`fit_elevation_area`; T43, hallazgo 3 del H3).
- **Clic** sobre la planta añade un vértice (el punto de lo que se ve bajo el ratón o, sin nada, el del plano de cota del GeoOrigin),
  **Retroceso** quita el último y **``L``** toma como traza la línea de una capa de líneas del proyecto que hay bajo el ratón
  (``gis.profiles.nearest_line``). Con cada cambio la traza se valida (``gis.profiles.validate_trace``) y el alzado se actualiza
  muestreando **en proceso** (P-1): las rejillas se leen **por ventana** —la caja de la traza más una celda,
  ``gis.profiles.trace_window``— y se guardan **por su hash** en :data:`CACHE` mientras la herramienta está abierta (P-2): una ventana
  que ya cubre la traza no se vuelve a leer, y una mayor sustituye a la anterior. La traza provisional se guarda en
  **coordenadas locales** (ADR-0005) y se dibuja en la planta **entera y encima de todo** con cualquier encuadre: proyectada a píxeles
  en float64 y pintada sin profundidad (:func:`paint_trace`; spec 028, T41), así que no la recorta la profundidad de la vista; el alzado lleva «Perfil provisional (sin guardar)» en su leyenda y en la barra de estado (UI-14).
- **El cursor sobre el alzado** (T10; RF-028-11): al mover el ratón por la región del alzado (:func:`elevation_point`), ``bl.draw.profile.hover``
  dice la abscisa, X, Y y la cota de cada superficie en ese punto, y la planta lleva su **marca** sobre la traza (``TRACE.mark``). Los dos
  se quitan al salir del alzado, al cambiar la traza y al cerrar, y **nunca** entran en el perfil, en lo guardado ni en lo exportado
  (RF-028-11): la orden solo pasa el píxel; la abscisa y las cotas son del dominio.
- **La vista del alzado** (spec 028, T40; RF-028-09, RF-028-14), con la herramienta y con un perfil guardado abierto, sin modificadores:
  **``V``** recorre la exageración vertical (H = V, ×2, ×5, ×10 y «ajustada»; ``bl.draw.profile.EXAGGERATIONS``), que la barra de estado
  dice y el alzado aplica y rotula siempre (T42); si con ella el perfil no cabe en alto, **Mayús+rueda o Ctrl+rueda** sobre el alzado lo
  sube y lo baja (``bl.draw.profile.scroll``; la rueda con un modificador, como el desplazamiento vertical de Blender, y la que ya pedía la
  T42). Solo la vista (D-9): ni el perfil ni lo guardado o exportado la llevan. **``A``** abre «Área entre dos superficies del perfil…» (:class:`GEOBLENDER_OT_gis_profile_area`, también en
  Topografía ▸ Perfiles): la segunda superficie por encima y por debajo de la primera, con ``gis.profiles.area_between`` (CALCULADO, m² con
  coma); sin perfil o con una sola superficie, en gris con su motivo (:func:`area_unavailable`). No escribe nada.
- **Nada se escribe en el proyecto** (RF-028-10, UI-18): la traza dibujada no es una capa (P-3) y guardar es «Guardar perfil» (T11).
  Intro comprueba la traza y abre «Guardar perfil de superficies…» (:class:`GEOBLENDER_OT_gis_save_profile`, interna): el nombre y dónde
  irá; guarda con ``gis.profile_store.save_profile`` en el proyecto o en la versión activa (D-7, DIFF-028c) y la herramienta pasa a
  enseñar lo guardado. Si no se puede guardar (:func:`save_unavailable`: el proyecto en solo lectura, la versión activa no editable), Intro
  lo dice y la herramienta sigue (UI-13).
- **Un perfil guardado se abre** con «Abrir en el alzado» (:class:`GEOBLENDER_OT_gis_open_profile`, interna, el botón de su ficha,
  ``bl.ui.profile_card``): lo guardado, sin recalcular, con «Obsoleto» y su causa si lo está (RF-028-06, RF-028-09) y su traza en planta;
  no se edita y Esc lo cierra. Las dos comparten con la herramienta la disposición, el alzado, el cursor y el cierre (``_ProfileModal``).
- **Esc** quita la traza, el alzado, el texto de la barra y la caché, y vuelve a la disposición de antes si la orden la cambió
  (UI-16). **Conmutar a Blender** (Ctrl+F10: el aviso de ``bl.ui.switcher`` o otro espacio de trabajo en la ventana) y **cambiar de
  proyecto** lo quitan igual, sin tocar la disposición (UI-11, UI-17); al conmutar, la ventana vuelve después a Geoblender en la
  disposición de antes, como con Esc (spec 028, T35). Al desactivar Geoblender, :func:`unregister`.
- **Los diálogos** (spec 028, T35; UI-34): sus botones son los de Geoblender (:func:`draw_footer`: el suyo y «Cancelar», en el idioma de
  Geoblender, no el «Cancel» de Blender); el de aceptar lanza otra instancia de la orden con lo escrito. Guardar un perfil o crear una serie
  con el nombre de uno guardado en el mismo sitio dice qué se pierde y pide marcar «Sustituir lo guardado» (UI-15, UI-20); al crear una
  serie, su primer perfil **con dato** se abre en el alzado (UI-24; T47: si ninguno tiene, el primero, con su aviso; :func:`opened_section`).
- **De un perfil a otro de la serie** (spec 028, T47; hallazgo 9 del H3): con un perfil de una serie abierto, **AvPág** pasa al siguiente y
  **RePág** al anterior (:data:`SERIES_KEYS`), con la exageración elegida y la cota a la que se desplazó el alzado; el rótulo y la barra
  dicen su PK y «n de N». En el primero y en el último no hacen nada y la barra lo dice hasta la siguiente tecla (UI-11). Un perfil suelto
  y la herramienta no las captan.

**La serie, la exportación y «Abrir perfil…»** (T12; RF-028-07, RF-028-08, RF-028-12, RF-028-23), las otras tres de Topografía ▸ Perfiles:

- «Serie de perfiles…» (:class:`GEOBLENDER_OT_gis_create_profile_series`): un diálogo con el eje de listas (la capa de líneas y su línea),
  la abscisa inicial, el paso, los semianchos, el longitudinal y las superficies; el paso de muestreo, plegado (UI-01, UI-02, UI-04). Antes
  de crear dice cuántos perfiles saldrán, los PK que se cortan (sin recortar nada) y dónde se guarda; «Crear la serie» la guarda con
  ``gis.profile_store.save_series`` en el proyecto o en la versión activa. Escribe: en gris con su causa en solo lectura o con la versión
  superada (``ProvenanceAwareOperator``).
- «Exportar perfiles…» (:class:`GEOBLENDER_OT_gis_export_profiles`): un perfil o una serie guardados al CSV de la T07
  (``export_profile_csv``) con la guarda de destinos de la 008 y la confirmación para sustituir; el DXF, en gris con «Disponible con la
  spec 023» (UI-13). No escribe en el proyecto: vale en solo lectura.
- «Abrir perfil…» (:class:`GEOBLENDER_OT_gis_open_saved_profile`): la lista de los perfiles guardados del proyecto y de la versión activa,
  cada perfil de una serie por su PK, y el elegido en el alzado, como «Abrir en el alzado».

En ``blender -b`` no hay regiones ni se aplica un cambio de espacio de trabajo: las pruebas sustituyen :func:`view_ray`,
:func:`pick_tolerance_m`, :func:`open_layout`, :func:`elevation_area` y :func:`restore_layout` (y :func:`elevation_point`; la orden de Blender
que mueve el borde del alzado, ``_move_edge``). El cálculo se importa al usarlo:
habilitar no carga ni el muestreo ni el alzado.
"""

from __future__ import annotations

import logging
import math
import sqlite3
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import bpy
import gpu
import numpy as np
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix

from ...core.errors import GeoblenderError
from ...core.georef import GeoOrigin, local_to_world, world_to_local
from ...core.i18n import tr
from ...core.provenance.undo import UndoKind
from ...gis.profile_provenance import OPEN_COMMAND, PROFILE, PROFILE_VERSION, SAVE_COMMAND, SERIES_COMMAND
from ..props.gis import GEOBLENDER_PG_gis_profile_surface
from ..scene import georef as scene_georef
from ..scene import project_session, undo_watch
from ..scene import versions as scene_versions
from ..ui import gate, switcher
from ..ui.constraint_panels import layer_label
from .core_provenance import ProvenanceAwareOperator, ensure_ready, error_text, read_only_dirs, version_unavailable, write_unavailable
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
SAVE_PROFILE = SAVE_COMMAND
RECOMPUTE_STALE = "geoblender.core_recompute_stale"
"""«Guardar perfil de superficies…» (interna, T11): el diálogo del nombre que abre Intro."""
OPEN_PROFILE = OPEN_COMMAND
"""«Abrir en el alzado» (interna, T11): el botón de la ficha de un perfil guardado."""
OPEN_SAVED_PROFILE = "geoblender.gis_open_saved_profile"
"""«Abrir perfil…» (T12): Topografía ▸ Perfiles; la lista de los perfiles guardados, cada uno de una serie por su PK."""
EXPORT_PROFILES = "geoblender.gis_export_profiles"
"""«Exportar perfiles…» (T12): Topografía ▸ Perfiles y Exportar ▸ Terreno y SIG; el CSV (el DXF, con la spec 023)."""
LAYOUT = "DESIGN_PROFILE"
"""La disposición del alzado: «Geoblender · Diseño y perfil» (``layouts.toml``); su segunda Vista 3D es la del alzado."""
ADD_KEYS = ("LEFTMOUSE",)
LINE_KEYS = ("L",)
UNDO_KEYS = ("BACK_SPACE",)
SAVE_KEYS = ("RET", "NUMPAD_ENTER")
CANCEL_KEYS = ("ESC",)
MOVE_KEYS = ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE")
"""Las teclas (plan 028 §5.5): clic añade, ``L`` toma una línea, Retroceso quita el último, Intro guarda y Esc cancela."""
EXAGGERATION_KEYS = ("V",)
AREA_KEYS = ("A",)
"""Las de la vista del alzado (spec 028, T40), sin modificadores y también con un perfil guardado abierto: ``V`` recorre la exageración
vertical (H = V, ×2, ×5, ×10 y «ajustada»; RF-028-09, D-9) y ``A`` abre el área entre dos superficies (RF-028-14), como la ``A`` de «Medir»."""
SCROLL_KEYS = {"WHEELUPMOUSE": 1, "WHEELDOWNMOUSE": -1}
"""La rueda sobre el alzado que no cabe en alto, con Mayús o con Ctrl (uno solo): lo sube (hacia cotas más altas) o lo baja (spec 028,
T42). En la Vista 3D de Blender Mayús+rueda desplaza en vertical y Ctrl+rueda en horizontal: el alzado no tiene desplazamiento horizontal
(la abscisa va siempre de 0 a la longitud), así que los dos lo suben y lo bajan; solo sobre el alzado, cuya escena no se ve. Con los dos
a la vez (girar la vista) o con Alt (orbitar), la rueda sigue siendo de Blender."""
SERIES_KEYS = {"PAGE_UP": -1, "PAGE_DOWN": 1}
"""Con un perfil de una serie en el alzado, sin modificadores (spec 028, T47; hallazgo 9 del H3): AvPág pasa al perfil siguiente de la
serie y RePág al anterior, como las páginas de un documento; en el primero y en el último no hacen nada y la barra de estado lo dice. En la
Vista 3D de Blender 5.2 RePág y AvPág sueltas no tienen nada (sí con Ctrl, cambiar de espacio de trabajo); Geoblender las tiene en «3D
View» para las secciones de R-16 (``geo_step_section``, aún provisional), que en «Diseño y perfil» no se usan mientras se mira una serie:
solo entonces las capta el modal. Con Ctrl, Mayús o Alt, en un perfil suelto y en la herramienta, pasan a Blender (``atajos.md`` §4)."""
AREA_COMMAND = "geoblender.gis_profile_area"
"""«Área entre dos superficies del perfil…» (T40; Topografía ▸ Perfiles y la tecla ``A`` del alzado)."""
PICK_PX = 12.0
"""Lo que puede distar del ratón (px a la escala 1) la línea que toma ``L``."""
PICK_FALLBACK_M = 10.0
"""Esa distancia en metros cuando la vista no la da."""
TRACE_COLOR = (1.0, 0.85, 0.25, 1.0)
LINE_PX = 2.0
POINT_PX = 7.0
MARK_COLOR = (1.0, 1.0, 1.0, 1.0)
MARK_PX = 11.0
"""La marca en planta del cursor sobre el alzado (RF-028-11): un punto blanco mayor que los vértices."""
_FIELD = {"SKIP_SAVE"}
_HIDDEN = {"HIDDEN", "SKIP_SAVE"}
CHOSEN: dict[tuple[str, str], tuple[str, ...]] = {}
"""La última selección de superficies de la herramienta y de la serie en la sesión (spec 028, T33): los uids marcados al aceptar, por el uid
del proyecto y el de la versión activa. Se vacía al desactivar Geoblender."""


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
    """La traza provisional en las Vistas 3D (``POST_VIEW``): sus vértices y la marca del cursor en locales float64 (ADR-0005), que
    :func:`_draw_trace` proyecta a píxeles en cada región (T41); uno a la vez."""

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
        self.local = world_to_local(np.asarray(points, dtype=np.float64), origin)

    def mark_at(self, point: np.ndarray | None) -> bool:
        """La marca del cursor en el punto absoluto ``point`` (X, Y, Z en float64) o ninguna (``None``); si cambió."""
        origin = _origin()
        if point is None or origin is None:
            changed, self.mark = self.mark is not None, None
            return changed
        self.mark = world_to_local(np.asarray(point, dtype=np.float64).reshape(1, 3), origin)[0]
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
    """El manejador ``POST_VIEW``: la traza, sus vértices y la marca del cursor, proyectados a píxeles de la región con su matriz
    (``bl.draw.profile.plan_trace``) y pintados encima de todo (:func:`paint_trace`; T41). En el área del alzado los tapa su fondo
    (``POST_PIXEL``, después)."""
    try:
        local, mark = TRACE.local, TRACE.mark
        context = bpy.context
        region, rv3d = context.region, context.region_data
        if local is None or region is None or rv3d is None:
            return
        from ..draw import profile as drawn

        size = (float(region.width), float(region.height))
        shown = drawn.plan_trace(local, mark, np.array(rv3d.perspective_matrix), size)
        paint_trace(shown, size, scale=float(context.preferences.system.pixel_size))
    except Exception:  # una traza por fotograma no ayuda a nadie
        LOGGER.debug("No se pudo dibujar la traza del perfil", exc_info=True)


def paint_trace(shown: Any, size: Sequence[float], *, scale: float) -> None:
    """Pinta la traza ``shown`` (un ``bl.draw.profile.PlanTrace``, en píxeles de la región de tamaño ``size``) **encima de todo**
    (T41, hallazgo 1 del H3): en coordenadas normalizadas de la región con z = 0, con la identidad en lugar de las matrices de la vista
    y sin prueba ni escritura de profundidad, así que ni el recorte en profundidad de la vista (``clip_start``, ``clip_end``) ni lo que
    hay delante la cortan. Deja el estado de ``gpu`` como estaba."""
    extent = np.array((float(size[0]), float(size[1])), dtype=np.float64)

    def ndc(px: np.ndarray) -> list[tuple[float, float, float]]:
        found = np.asarray(px, dtype=np.float64).reshape(-1, 2) / extent * 2.0 - 1.0
        return [(float(x), float(y), 0.0) for x, y in found]

    state = (gpu.state.depth_test_get(), gpu.state.depth_mask_get(), gpu.state.blend_get())
    gpu.state.depth_test_set("NONE")
    gpu.state.depth_mask_set(False)
    gpu.state.blend_set("ALPHA")
    try:
        with gpu.matrix.push_pop(), gpu.matrix.push_pop_projection():
            gpu.matrix.load_identity()
            gpu.matrix.load_projection_matrix(Matrix.Identity(4))
            if len(shown.segments):
                shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
                shader.uniform_float("viewportSize", (float(extent[0]), float(extent[1])))
                shader.uniform_float("lineWidth", LINE_PX * scale)
                shader.uniform_float("color", TRACE_COLOR)
                batch_for_shader(shader, "LINES", {"pos": ndc(shown.segments)}).draw(shader)
            points = gpu.shader.from_builtin("POINT_UNIFORM_COLOR")
            if len(shown.vertices):
                gpu.state.point_size_set(POINT_PX * scale)
                points.uniform_float("color", TRACE_COLOR)
                batch_for_shader(points, "POINTS", {"pos": ndc(shown.vertices)}).draw(points)
            if shown.mark is not None:
                gpu.state.point_size_set(MARK_PX * scale)
                points.uniform_float("color", MARK_COLOR)
                batch_for_shader(points, "POINTS", {"pos": ndc(shown.mark)}).draw(points)
    finally:
        gpu.state.depth_test_set(state[0])
        gpu.state.depth_mask_set(state[1])
        gpu.state.blend_set(state[2])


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


EDGE_GAP_PX = 8
"""Lo más que separa, en px de la ventana, dos áreas que comparten un borde (Blender deja uno o dos píxeles por lado)."""


def _move_edge(context: Any, window: Any, area: Any, x: int, y: int, delta: int) -> str:
    """Mueve ``delta`` px hacia arriba el borde de las áreas por el punto ``(x, y)`` de la ventana (``screen.area_move``, con la ventana,
    su pantalla y ``area``): «FINISHED», «CANCELLED» o «POLL» si Blender no la acepta ahora (solo la deja con el ratón fuera de toda
    región, como cuando se arrastra un borde; T43)."""
    with bpy.context.temp_override(window=window, screen=window.screen, area=area):
        if not bpy.ops.screen.area_move.poll():
            return "POLL"
        return next(iter(bpy.ops.screen.area_move(x=int(x), y=int(y), delta=int(delta))), "CANCELLED")


def fit_elevation_area(context: Any, area: Any) -> bool:
    """Da al área del alzado ``area`` su alto mínimo por la escala de la interfaz (spec 028, T43; hallazgo 3 del H3:
    ``bl.draw.profile.area_height``), subiendo el borde que comparte con la vista en planta, justo encima y del mismo ancho, sin quitarle a
    esta más de la mitad de la columna. Si ya lo tiene, sin la planta encima (otra disposición de la persona) o sin ventana, nada. Solo la
    disposición: ni el perfil ni el proyecto. ``False`` si Blender no deja mover el borde ahora (hay que volver a intentarlo en otro
    evento); ``True`` si está hecho o no hay nada que hacer (si Blender no encuentra el borde, no se insiste)."""
    from ..draw import profile as drawn

    window = getattr(context, "window", None)
    screen = getattr(window, "screen", None)
    try:
        if area is None or screen is None:
            return True
        x, y, width, height = (int(getattr(area, name)) for name in ("x", "y", "width", "height"))
        above = [other for other in getattr(screen, "areas", ()) if other is not area and other.type == "VIEW_3D"
                 and abs(int(other.x) - x) <= EDGE_GAP_PX and abs(int(other.width) - width) <= EDGE_GAP_PX
                 and 0 <= int(other.y) - (y + height) <= EDGE_GAP_PX]
        if len(above) != 1:
            return True
        plan = above[0]
        scale = float(context.preferences.system.ui_scale)
        wanted = drawn.area_height(height, int(plan.y) + int(plan.height) - y, scale)
        if wanted <= height:
            return True
        edge = (y + height - 1 + int(plan.y)) // 2
        answer = _move_edge(context, window, area, x + width // 2, edge, wanted - height)
    except Exception:  # noqa: BLE001 - la disposición es una ayuda: el alzado se dibuja igual
        LOGGER.debug("No se pudo dar su alto al área del alzado", exc_info=True)
        return True
    if answer == "CANCELLED":
        LOGGER.debug("Blender no movió el borde del área del alzado")
    return answer != "POLL"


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


def view_keys_text(exaggeration: float | None, surfaces: int) -> str:
    """Las teclas de la vista del alzado en la barra de estado (spec 028, T40; RF-028-09, RF-028-14; UI-32): ``V`` y la exageración
    elegida («V: exageración (H = V)») y, si el perfil tiene dos superficies o más, ``A`` para el área entre dos de ellas."""
    from ..draw import profile as drawn

    parts = [tr("V: exaggeration ({value})", value=drawn.exaggeration_text(exaggeration))]
    if surfaces >= 2:
        parts.append(tr("A: area between surfaces"))
    return " · ".join(parts)


def series_keys_text() -> str:
    """Las teclas para pasar de un perfil a otro de una serie en la barra de estado (spec 028, T47; UI-32)."""
    return tr("PgUp/PgDn: previous/next profile")


def series_position_text(position: int, count: int) -> str:
    """«2 de 12»: el lugar del perfil abierto en su serie (desde 1; T47)."""
    return tr("{position} of {count}", position=int(position), count=int(count))


def series_end_text(section_name: str, *, last: bool) -> str:
    """Lo que dice la barra de estado si RePág o AvPág no tienen adónde ir (T47; UI-13): el perfil abierto es el primero o el último. La
    serie no se nombra: va justo después, con el perfil y su «n de N», y así el aviso cabe con cualquier nombre."""
    if last:
        return tr("{profile} is the last profile of the series", profile=section_name)
    return tr("{profile} is the first profile of the series", profile=section_name)


def _has_data(profile: Any) -> bool:
    """Si alguna superficie del perfil tiene cota en alguna estación (si no, el alzado dice «Sin dato»)."""
    return bool(np.isfinite(np.asarray(profile.z, dtype=np.float64)).any())


def opened_section(stored: Any) -> tuple[int, str]:
    """El perfil de la serie ``stored`` que se abre al crearla (spec 028, T47; hallazgo 9 del H3; UI-24): el primero **con dato** (su
    ``index``) y ``''``; si ninguno tiene, el primero y el aviso que lo dice."""
    for section in stored.sections:
        if _has_data(section.profile):
            return int(section.index), ""
    first = stored.sections[0]
    return int(first.index), tr("None of the {count} profiles of the series «{name}» has elevations: the first one, {profile}, is opened",
                                count=len(stored.sections), name=stored.name, profile=first.name)


def status_text(count: int, length_m: float | None, *, source: str = "", notice: str = "", view: str = "") -> str:
    """El texto de la barra de estado mientras se dibuja (UI-14, UI-32): lo último que pasó, el perfil provisional con sus vértices y
    su longitud, la línea de la que sale, las teclas y las de la vista del alzado (``view``, :func:`view_keys_text`; T40)."""
    from ...core import magnitudes

    keys = tr("Click: add a vertex · L: take the line of a layer under the mouse · Backspace: remove the last · Enter: save · Esc: cancel")
    length = magnitudes.format("length", length_m) if length_m is not None else magnitudes.format("length", 0.0)
    state = (tr("Provisional profile (not saved): 1 vertex, {length}", length=length) if count == 1
             else tr("Provisional profile (not saved): {vertices} vertices, {length}", vertices=count, length=length))
    return " · ".join(part for part in (notice, state, source, view, keys) if part)


# --- Las listas: las capas de líneas y las superficies (UI-04) ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LineLayer:
    """Una capa de líneas del proyecto que puede dar la traza de un perfil o el eje de una serie: su dato, su nombre sin el prefijo de su
    familia y sus líneas de una sola parte como ``(número, nombre, vértices (k, 2) absolutos)``."""

    name: str
    label: str
    lines: tuple[tuple[int, str, np.ndarray], ...]


def line_layers(project: Any) -> list[LineLayer]:
    """Las capas de líneas del proyecto (``gis_fea_``) con sus líneas de una sola parte, cada una con su nombre (el campo «nombre» o
    «name»; sin él, su número). Lo que no se puede leer queda en el registro técnico y no sale."""
    from ...gis import provenance as gis_provenance
    from ...gis import store as gis_store

    found: list[LineLayer] = []
    try:
        records = gis_store.list_gis_datasets(project, families=(gis_provenance.FEATURES,))
    except (GeoblenderError, sqlite3.Error, OSError, ValueError):
        LOGGER.warning("No se pudieron listar las capas de líneas para el perfil", exc_info=True)
        return found
    for record in records:
        try:
            layer = gis_store.load_features(project, record)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudo leer la capa «%s» para el perfil", record.name, exc_info=True)
            continue
        if getattr(layer, "kind", "") != "line":
            continue
        names = next((values for column, values in layer.values.items() if column.lower() in ("nombre", "name")), None)
        lines = []
        for index, (fid, parts) in enumerate(zip(layer.fids, layer.parts, strict=True)):
            if len(parts) != 1:
                continue
            name = str(names[index]) if names is not None and names[index] else str(fid)
            lines.append((int(fid), name, np.asarray(parts[0][0], dtype=np.float64)[:, :2]))
        found.append(LineLayer(record.name, layer_label(record.name), tuple(lines)))
    return found


def offered_surfaces(project: Any, version: str) -> list[Any]:
    """Las superficies que puede usar un perfil (``reserves.surfaces.profile_surfaces``) con su nombre para una persona en ``label`` (spec 028,
    T33; UI-06, UI-08): el que ya trae (el MDT de un avance) o el título de su dato (``core.views.card.dataset_title``: el que da el lector de
    su módulo o, sin él, su nombre legible, «Corta llano» de ``gis_dtm_corta_llano``), nunca la clave interna; lo congelado, con su revisión
    («Final · V01.r1»). Un nombre que se repetiría lleva su número («Llano (2)»): el perfil los guarda únicos. Solo lee."""
    from dataclasses import replace

    from ...core.views.card import dataset_title
    from ...reserves.surfaces import profile_surfaces

    offered = profile_surfaces(project, version)
    named: list[Any] = []
    seen: dict[str, int] = {}
    with project.read() as conn:
        for surface in offered:
            label = surface.label or dataset_title(project, conn, surface.version_uid, surface.name)
            if str(surface.status) == "frozen" and surface.revision:
                label = f"{label} · {surface.revision}"
            seen[label] = seen.get(label, 0) + 1
            if seen[label] > 1:
                label = f"{label} ({seen[label]})"
            named.append(replace(surface, label=label))
    return named


def fill_surfaces(rows: Any, offered: list[Any], proposed: tuple[str, ...], remembered: tuple[str, ...] = ()) -> None:
    """Llena la lista de superficies ``rows`` (una ``CollectionProperty`` de ``GEOBLENDER_PG_gis_profile_surface``) con ``offered``
    (:func:`offered_surfaces`): su nombre, su versión y su estado, marcadas las de ``remembered`` (la última selección de la sesión,
    :data:`CHOSEN`) si alguna sigue en la lista o, si no, las de ``proposed`` (``reserves.surfaces.proposed_profile_surfaces``; UI-04, T33)."""
    uids = {surface.uid for surface in offered}
    marked = set(remembered) & uids or set(proposed)
    rows.clear()
    for surface in offered:
        row = rows.add()
        row.name, row.label, row.detail = surface.uid, surface.shown, surface_detail(surface)
        row.use = surface.uid in marked


def prepare_surfaces(owner: Any, project: Any, version: str) -> list[Any]:
    """Lo que hace el diálogo de la herramienta y de la serie (``owner``) al abrirse: las superficies (:func:`offered_surfaces`) en su lista,
    marcadas las de la última selección de la sesión o las propuestas (:func:`fill_surfaces`), que quedan arriba (``owner._featured``,
    :func:`draw_surfaces`), y «Otras superficies» plegada. Devuelve las ofrecidas."""
    from ...reserves.surfaces import proposed_profile_surfaces

    offered = offered_surfaces(project, version)
    fill_surfaces(owner.surfaces, offered, proposed_profile_surfaces(project, offered, version), CHOSEN.get((str(project.uid), version), ()))
    owner._featured = frozenset(row.name for row in owner.surfaces if row.use)
    owner.show_other_surfaces = False
    return offered


def remember_surfaces(project: Any, version: str, chosen: list[Any]) -> None:
    """Recuerda en la sesión las superficies aceptadas (:data:`CHOSEN`; spec 028, T33)."""
    CHOSEN[(str(project.uid), version)] = tuple(surface.uid for surface in chosen)


def chosen_surfaces(rows: Any, offered: list[Any]) -> list[Any]:
    """Las superficies marcadas en ``rows``, en el orden de ``offered``."""
    wanted = [row.name for row in rows if row.use]
    by_uid = {surface.uid: surface for surface in offered}
    return [by_uid[uid] for uid in wanted if uid in by_uid]


def draw_surfaces(layout: Any, rows: Any, owner: Any) -> None:
    """La lista de superficies del diálogo de ``owner`` (la herramienta o la serie; UI-01, UI-04, UI-28; spec 028, T33): arriba, las marcadas
    al abrirlo (``owner._featured``); las demás, en «Otras superficies (n)», plegada (``owner.show_other_surfaces``); si al abrirlo no había
    ninguna marcada, todas a la vista y el aviso de elegir. En cada parte, agrupadas por su versión y su estado («V01 · vigente», una etiqueta
    encima de cada grupo) y por su nombre: una casilla por superficie con el nombre **entero** (si no cabe en una línea, sigue en las de
    debajo, alineado con el texto de la casilla)."""
    featured = set(getattr(owner, "_featured", ()) or ())
    layout.label(text=tr("Surfaces of the profile"), translate=False)
    if not any(row.use for row in rows):
        _wrapped(layout, tr("Mark the surfaces to draw in the profile"), icon="INFO")
    first = [row for row in rows if row.name in featured] if featured else list(rows)
    others = [row for row in rows if row.name not in featured] if featured else []
    _draw_groups(layout, first)
    if not others:
        return
    shown = bool(owner.show_other_surfaces)
    layout.prop(owner, "show_other_surfaces", text=tr("Other surfaces ({count})", count=len(others)),
                icon="TRIA_DOWN" if shown else "TRIA_RIGHT", emboss=False, translate=False)
    if shown:
        _draw_groups(layout, others)


def _draw_groups(layout: Any, rows: list[Any]) -> None:
    """``rows`` agrupadas por su versión y su estado y, en cada grupo, por su nombre, con el nombre entero (:func:`draw_surfaces`)."""
    from ..ui import labels

    width = labels.dialog_width(DIALOG_WIDTH)
    groups: dict[str, list[Any]] = {}
    for row in rows:
        groups.setdefault(row.detail, []).append(row)
    for detail, members in groups.items():
        column = layout.column(align=True)
        column.label(text=detail, translate=False)
        for row in sorted(members, key=lambda item: item.label.casefold()):
            lines = labels.wrapped(row.label, width, icon=True) or [row.label]
            column.prop(row, "use", text=lines[0], translate=False)
            for line in lines[1:]:
                column.label(text=line, icon="BLANK1", translate=False)


# --- Los botones de los diálogos y sustituir lo guardado (T35) ---------------------------------------------------------------------------


def _pass(buttons: Any, name: str, value: Any) -> None:
    try:
        setattr(buttons, name, value)
    except (AttributeError, TypeError, ValueError):  # una lista cuyo valor ya no está: la orden dirá lo que falta
        LOGGER.debug("El valor «%s» del diálogo no pasa a su botón", name, exc_info=True)


def _pass_rows(target: Any, rows: Any) -> None:
    """Copia la lista de superficies ``rows`` en la de las propiedades del botón (``target``)."""
    if target is None or not hasattr(target, "add"):
        return
    target.clear()
    for row in rows:
        item = target.add()
        item.name, item.label, item.detail, item.use = row.name, row.label, row.detail, bool(row.use)


def draw_footer(layout: Any, idname: str, confirm: str, owner: Any, names: Sequence[str] = (), *, values: Mapping[str, Any] | None = None,
                blocked: bool = False) -> Any:
    """Los botones de un diálogo de la 028 (spec 028, T35; UI-34, UI-16; ``docs/trampas.md`` §5): ``confirm`` y «Cancelar» en el idioma de
    Geoblender, en lugar de los de ``invoke_props_dialog`` (el de cancelar, en el de Blender: «Cancel»). ``confirm`` lanza **otra
    instancia** de ``idname`` sin volver a abrir el diálogo (``EXEC_DEFAULT``) con las propiedades ``names`` de ``owner``, su lista de
    superficies (si la tiene) y ``values``; los dos cierran el diálogo. Con ``blocked``, ``confirm`` en gris (lo que lo impide lo dice el
    diálogo encima) y solo «Cancelar» lo cierra. Devuelve las propiedades del botón (``None`` si está en gris o fuera de un diálogo)."""
    layout.operator_context = "EXEC_DEFAULT"
    if blocked:
        split = layout.split(factor=0.5)
        row = split.row()
        row.enabled = False
        row.operator(idname, text=confirm, translate=False)
        split.row().template_popup_confirm("", text="", cancel_text=tr("Cancel"), translate=False)
        return None
    buttons = layout.template_popup_confirm(idname, text=confirm, cancel_text=tr("Cancel"), translate=False)
    if buttons is None:  # fuera de un diálogo, Blender no los dibuja
        return None
    for name in names:
        _pass(buttons, name, getattr(owner, name))
    for name, value in (values or {}).items():
        _pass(buttons, name, value)
    if hasattr(owner, "surfaces"):
        _pass_rows(getattr(buttons, "surfaces", None), owner.surfaces)
    return buttons


def saved_named(name: str, version_uid: str, saved: Iterable[Any]) -> Any | None:
    """El perfil o la serie de ``saved`` (``gis.profile_store.SavedProfile``) que sustituiría guardar ``name`` en la versión ``version_uid``
    (``''``: el proyecto): el del mismo dato (``dataset_name``) en el mismo sitio; ``None`` si no hay (o el nombre no vale: lo dirá guardar)."""
    from ...gis import profile_store  # al usarlo: habilitar no lo carga

    try:
        key = profile_store.dataset_name(name, profile_store.TRACE)
        return next((item for item in saved if item.version_uid == version_uid
                     and profile_store.dataset_name(item.name, profile_store.TRACE) == key), None)
    except GeoblenderError:
        return None


def free_name(kind: str, version_uid: str, saved: Iterable[Any]) -> str:
    """El nombre propuesto para guardar un perfil (``kind`` ``"profile"``: «Perfil 1», «Perfil 2»…) o una serie (``"series"``: «Serie 1»…)
    en la versión ``version_uid`` (``''``: el proyecto): el primero que no sustituye nada de ``saved`` ahí (spec 028, T44; UI-21: el
    diálogo no abre en conflicto con lo guardado), en el idioma de Geoblender."""
    number = 1
    while True:
        name = tr("Series {number}", number=number) if kind == "series" else tr("Profile {number}", number=number)
        if saved_named(name, version_uid, saved) is None:
            return name
        number += 1


def replaced_text(item: Any, where: str) -> str:
    """Lo que se pierde al sustituir lo guardado ``item`` (UI-15): «El perfil «Norte» ya está guardado en el proyecto: si se sustituye, se
    pierden su traza y sus cotas» o, de una serie, sus perfiles; ``where``, «en el proyecto» o «en la versión V01»."""
    from ...gis import profile_store  # al usarlo: habilitar no lo carga

    if item.kind != profile_store.KIND_SERIES:
        return tr("The profile «{name}» is already saved {where}: replacing it loses its trace and its elevations", name=item.name, where=where)
    if len(item.sections) == 1:
        return tr("The series «{name}» is already saved {where}: replacing it loses its profile", name=item.name, where=where)
    return tr("The series «{name}» is already saved {where}: replacing it loses its {count} profiles", name=item.name, where=where,
              count=len(item.sections))


def refused_text(item: Any, where: str) -> str:
    """Por qué no se guarda sin marcar «Sustituir lo guardado» (un guion o la casilla sin marcar): lo que se perdería y qué hacer."""
    return tr("{text}. Mark «Replace the saved one» or change the name; nothing has been saved", text=replaced_text(item, where))


def saved_already_text(item: Any, where: str) -> str:
    """«El perfil «Norte» ya está guardado en el proyecto» o «La serie «…» ya está guardada en la versión V01» (el aviso de sustituir; T40)."""
    from ...gis import profile_store  # al usarlo: habilitar no lo carga

    if item.kind != profile_store.KIND_SERIES:
        return tr("The profile «{name}» is already saved {where}", name=item.name, where=where)
    return tr("The series «{name}» is already saved {where}", name=item.name, where=where)


def replace_box_text(item: Any) -> str:
    """El texto de la casilla de sustituir, con lo que se pierde (T40): «Sustituir lo guardado: se pierden su traza y sus cotas» o, de una
    serie, sus perfiles."""
    from ...gis import profile_store  # al usarlo: habilitar no lo carga

    if item.kind != profile_store.KIND_SERIES:
        return tr("Replace the saved one: its trace and its elevations are lost")
    if len(item.sections) == 1:
        return tr("Replace the saved one: its profile is lost")
    return tr("Replace the saved one: its {count} profiles are lost", count=len(item.sections))


def draw_replace(layout: Any, owner: Any, item: Any, where: str) -> None:
    """Que ya está guardado y dónde (en rojo, con su icono) y la casilla «Sustituir lo guardado» con lo que se pierde, aparte del botón
    principal y sin marcar (UI-15, UI-20, UI-21). Spec 028, T40: lo que se pierde va en el texto de la casilla, no en otra línea, para que
    «Serie de perfiles…» quepa a 1,5556 (UI-01)."""
    _wrapped(layout, saved_already_text(item, where), alert=True, icon="ERROR")
    row = layout.row()
    row.use_property_split = False
    row.prop(owner, "replace", text=replace_box_text(item), translate=False)


def where_text(version_code: str) -> str:
    """«en el proyecto» o «en la versión V01»."""
    return tr("in the version {version}", version=version_code) if version_code else tr("in the project")


# --- La orden ----------------------------------------------------------------------------------------------------------------------------


_RUNNING: list[Any] = []
"""La orden abierta (una a la vez: la herramienta o un perfil guardado abierto), para cerrarla al desactivar Geoblender."""


def running_tool() -> Any | None:
    """La herramienta de perfil o el perfil guardado abiertos ahora (``None`` si no hay ninguno)."""
    return _RUNNING[-1] if _RUNNING else None


class _ProfileModal:
    """Lo común de la herramienta de perfil y de un perfil guardado abierto (spec 028, T09 a T11): la disposición y el área del alzado,
    la traza en planta, el cursor sobre el alzado, la barra de estado y el cierre (Esc, conmutar, otro proyecto). Con ``_editing`` (la
    herramienta) los clics, ``L``, Retroceso e Intro dibujan y guardan; sin él (un perfil guardado), todo pasa a Blender salvo Esc."""

    def _begin(self, context: Any, project: Any, version: str, chosen: list[Any]) -> None:
        """El estado inicial: la disposición del alzado, la traza, el aviso del conmutador y la barra. Nada se escribe en el proyecto."""
        close_all()
        self._project, self._version, self._chosen = project, version, chosen
        self._points: list[np.ndarray] = []
        self._source: tuple[str, int] | None = None
        self._source_text = ""
        self._profile: Profile | None = None
        self._step = 0.0
        self._editing = True
        self._saved: tuple[str, str] | None = None
        self._saved_text = ""
        self._stale = ""
        self._notice = ""
        self._series: Any = None  # la serie guardada abierta (T47): RePág y AvPág recorren sus perfiles
        self._position = 0
        self._passing = False  # el aviso de un extremo de la serie en la barra: se quita con la siguiente tecla (UI-11)
        self._ended = False
        self._area: Any = None
        self._text = ""
        self._text_on: Any = None
        self._window = getattr(context, "window", None)
        self._exaggeration: float | None = 1.0  # H = V al abrir la herramienta o un perfil (RF-028-09; T40); None, «ajustada» (T42)
        self._target, self._previous = open_layout(context)
        self._arrived = False
        self._fitting = True  # T43: el alto mínimo del área del alzado, en cuanto se encuentre y Blender deje mover su borde
        self._hook = self._abort
        switcher.add_blender_hook(self._hook)
        _RUNNING.append(self)
        TRACE.start()
        self._find_area(context)

    # --- El modal ---------------------------------------------------------------------------------------------------------------------

    def modal(self, context: Any, event: Any) -> set[str]:
        if self._ended:
            return {"CANCELLED"}
        if self._left(context):
            return self._cancel(context, restore=False)
        if self._area is None and self._find_area(context):
            self._show()
        elif self._fitting and self._area is not None:
            self._fit(context)
        kind, value = getattr(event, "type", ""), getattr(event, "value", "")
        if kind in MOVE_KEYS:
            self._hover(context, event)
        if value != "PRESS":
            self._put(context)
            return {"PASS_THROUGH"}
        if kind in CANCEL_KEYS:
            return self._cancel(context, restore=True)
        if self._passing:  # el aviso de un extremo de la serie dura hasta la siguiente tecla (UI-11)
            self._passing = False
            self._status(context)
        if self._series is not None and kind in SERIES_KEYS and not _modified(event):
            self._turn(context, SERIES_KEYS[kind])
            return {"RUNNING_MODAL"}
        if self._profile is not None and kind in SCROLL_KEYS and _scrolls(event) and elevation_point(context, event, self._area) is not None:
            from ..draw import profile as drawn  # T42: el alzado, arriba y abajo; también con un perfil guardado abierto

            drawn.scroll(SCROLL_KEYS[kind])
            return {"RUNNING_MODAL"}
        if self._profile is not None and kind in EXAGGERATION_KEYS + AREA_KEYS and not _modified(event):
            if kind in EXAGGERATION_KEYS:  # la vista del alzado (T40): también con un perfil guardado abierto
                self._exaggerate(context)
            else:
                self._area_keys(context)
            return {"RUNNING_MODAL"}
        if not self._editing:
            return {"PASS_THROUGH"}  # un perfil guardado no se edita: orbitar, encuadrar y los menús siguen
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
        if self._area is not None:
            self._fit(context)
        return self._area is not None

    def _fit(self, context: Any) -> None:
        """El alto mínimo del área del alzado por la escala (T43, :func:`fit_elevation_area`): hasta que se hace o no hay nada que hacer,
        se intenta en cada evento (Blender solo deja mover un borde con el ratón fuera de toda región)."""
        self._fitting = not fit_elevation_area(context, self._area)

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

    def _note(self) -> str:
        """Lo que dice la leyenda del alzado: «Perfil provisional (sin guardar)» (UI-14) o el nombre del perfil guardado y, si lo está,
        «Obsoleto: …» con su causa (RF-028-06)."""
        if self._saved is None:
            return tr("Provisional profile (not saved)")
        name = tr("Saved profile «{name}»", name=self._saved[0])
        if self._series is None:
            return f"{name} · {self._stale}" if self._stale else name
        # De una serie (T47): la causa entera y lo que la rehace, aquí y en cabeceras aparte; la barra de estado lleva la forma corta.
        redo = tr("{path} redoes it", path=_recompute_path()) if self._stale else ""
        return "\n".join(part for part in (f"{name} · {self._position_text()}", self._stale, redo) if part)

    def _position_text(self) -> str:
        """«2 de 12» con un perfil de una serie abierto (T47); si no, nada."""
        if self._series is None:
            return ""
        return series_position_text(self._position + 1, len(self._series.sections))

    def _show(self, *, keep_centre: bool = False) -> None:
        """El alzado del perfil en su área, con su nota; sin perfil o sin área, ninguno. Con ``keep_centre`` (otro perfil de la misma serie,
        T47), el alzado sigue en la cota a la que se desplazó (T42), dentro de las del perfil nuevo."""
        if self._profile is None or self._area is None:
            _hide_elevation()
            return
        from ..draw import profile as drawn

        drawn.show(self._profile, self._area, exaggeration=self._exaggeration, note=self._note(), keep_centre=keep_centre)

    def _exaggerate(self, context: Any) -> None:
        """``V`` (T40; RF-028-09, D-9): la exageración vertical siguiente de ``bl.draw.profile.EXAGGERATIONS`` (H = V, ×2, ×5, ×10,
        «ajustada» y otra vez H = V), solo en la vista: el perfil, la traza y lo guardado no cambian. El alzado la aplica y la rotula
        siempre; si con ella no cabe en alto, sigue en la cota que se miraba y se desplaza con la rueda (T42)."""
        from ..draw import profile as drawn

        self._exaggeration = drawn.next_exaggeration(self._exaggeration)
        self._show()
        self._status(context)

    def _area_keys(self, context: Any) -> None:
        """``A`` (T40; RF-028-14): abre «Área entre dos superficies del perfil…» o, si no se puede (una sola superficie), dice por qué en
        la barra de estado sin abrir nada (UI-13)."""
        reason = area_unavailable()
        if reason is not None:
            self._status(context, reason)
            return
        open_area_dialog(context)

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

    def _view_keys(self) -> str:
        """Las teclas de la vista del alzado (T40), solo con un perfil en el alzado."""
        if self._profile is None:
            return ""
        keys = view_keys_text(self._exaggeration, len(self._profile.names))
        return f"{keys} · {series_keys_text()}" if self._series is not None else keys

    def _status(self, context: Any, notice: str = "") -> None:
        if self._saved is None:
            self._text = status_text(len(self._points), self._length(), source=self._source_text, notice=notice, view=self._view_keys())
        else:
            if self._series is None:
                self._text = saved_status_text(self._saved_text, self._stale, notice=notice, view=self._view_keys())
            else:
                saved = f"{self._saved_text} · {self._position_text()}"
                self._text = series_status_text(saved, self._stale, notice=notice, view=self._view_keys(),
                                                width_px=_status_width(getattr(self, "_window", None)))
        self._put(context)
        _redraw(context)

    def _put(self, context: Any) -> None:
        """Pone en la barra de estado el último texto (UI-32) y recuerda dónde, para quitarlo al cerrar."""
        workspace = _workspace_of(context)
        if workspace is not None:
            workspace.status_text_set(self._text)
            self._text_on = workspace

    def view_saved(self, context: Any, stored: Any, stale: str | None, section_index: int = 0) -> None:
        """Enseña el perfil guardado ``stored`` (``gis.profile_store.StoredProfile``; de una serie, su perfil número ``section_index``, el
        primero si no lo tiene) en el alzado y su traza en planta, con su nombre (el de la serie con el PK de su perfil) y, si lo está,
        «Obsoleto» con su causa ``stale`` (RF-028-06, RF-028-09): lo guardado, tal cual (no se recalcula). Desde aquí, ya no se edita (Esc
        lo cierra). De una serie, RePág y AvPág pasan a sus otros perfiles (:meth:`_turn`; T47). Nada se escribe."""
        position = next((at for at, item in enumerate(stored.sections) if item.index == section_index), 0)
        self._show_section(context, stored, position, stale)

    def _show_section(self, context: Any, stored: Any, position: int, stale: str | None, *, keep_centre: bool = False) -> None:
        """Enseña el perfil número ``position`` (en su orden) de lo guardado ``stored`` (:meth:`view_saved`, :meth:`_turn`); con
        ``keep_centre``, en la cota a la que se desplazó el alzado (T42, T47)."""
        section = stored.sections[position]
        shown = str(stored.name) if stored.kind != "series" else f"{stored.name} · {section.name}"
        self._series = stored if stored.kind == "series" else None
        self._position = position
        self._editing = False
        self._saved = (shown, str(stored.version_uid))
        self._saved_text = saved_text(SimpleNamespace(name=shown), self._version_code(stored.version_uid))
        self._stale = stale or ""
        self._points = [np.array(point, dtype=np.float64) for point in section.trace]
        self._source, self._source_text = None, ""
        self._profile = section.profile
        CACHE.clear()
        self._mark(None)
        self._show(keep_centre=keep_centre)
        self._plan()
        self._status(context)

    def _turn(self, context: Any, delta: int) -> None:
        """RePág (``delta`` = −1) o AvPág (+1) con un perfil de una serie abierto (spec 028, T47; hallazgo 9 del H3): el anterior o el
        siguiente de la serie, con la exageración elegida y la cota a la que se desplazó el alzado (T42), su traza en planta y su «n de N».
        En el primero o el último, nada: la barra de estado lo dice hasta la siguiente tecla (UI-11, UI-13). Solo la vista: nada se escribe."""
        stored = self._series
        wanted = self._position + int(delta)
        if not 0 <= wanted < len(stored.sections):
            section = stored.sections[self._position]
            self._status(context, series_end_text(section.name, last=delta > 0))
            self._passing = True
            return
        self._show_section(context, stored, wanted, self._stale, keep_centre=True)

    def _version_code(self, version_uid: str) -> str:
        if not version_uid:
            return ""
        shown = scene_versions.active()
        if shown is not None and shown.uid == version_uid:
            return str(shown.code)
        with self._project.read() as conn:
            from ...core.versions import read as versions_read

            found = versions_read.version(conn, version_uid)
        return version_uid if found is None else str(found.code)

    def open_saved(self, context: Any, name: str, version_uid: str, section_index: int = 0) -> set[str]:
        """Abre el perfil guardado ``name`` (del proyecto o de la versión ``version_uid``; de una serie, su perfil ``section_index``) en el
        alzado, con lo guardado y su obsolescencia, y empieza el modal (Esc lo cierra). Nada se escribe."""
        from ...core import i18n
        from ...gis import profile_store  # al usarlo: habilitar no lo carga

        project = current_project()
        if project is None:
            self.report({"ERROR"}, open_reason() or "")  # type: ignore[attr-defined]
            return {"CANCELLED"}
        try:
            stored = profile_store.read_profile(project, name, version_uid=version_uid)
            stale = profile_store.profile_stale_text(project, name, version_uid=version_uid, language=i18n.language())
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))  # type: ignore[attr-defined]
            return {"CANCELLED"}
        if not stored.sections:
            self.report({"ERROR"}, tr("The saved profile «{name}» is empty", name=name))  # type: ignore[attr-defined]
            return {"CANCELLED"}
        self._begin(context, project, scene_versions.active_version() or "", [])
        self.view_saved(context, stored, stale, section_index)
        if stale:
            self.report({"WARNING"}, tr("{profile} · {stale}", profile=self._saved_text, stale=stale))  # type: ignore[attr-defined]
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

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
        """El aviso de ``bl.ui.switcher`` al conmutar a Blender (UI-17): se quita todo en el acto y, al volver, la disposición de antes
        (:meth:`_keep_previous`); el siguiente evento cierra el modal."""
        self._ended = True
        self._keep_previous()
        self._clear(None)

    def _keep_previous(self) -> None:
        """Al dejar la herramienta en la interfaz de Blender (Ctrl+F10), lo que hace Esc con la disposición, para cuando se vuelva (UI-16;
        spec 028, T35): la ventana no se cambia ahora (está en Blender), pero el conmutador la devolverá a la disposición de antes de abrir
        la herramienta, no a «Diseño y perfil» (``bl.ui.switcher``: la última de Geoblender de la ventana). Si la orden no cambió la
        disposición, o la ventana ya apunta a otra, nada."""
        window, previous, target = getattr(self, "_window", None), getattr(self, "_previous", None), getattr(self, "_target", None)
        if window is None or not previous or previous == target:
            return
        try:
            state = switcher.window_state(window)
        except ReferenceError:  # la ventana ya no está
            return
        if state.last_geoblender in (None, target):
            state.last_geoblender = previous

    def _cancel(self, context: Any, *, restore: bool) -> set[str]:
        """Esc, conmutar o cambiar de proyecto: sin traza, alzado ni texto en la barra (UI-16, UI-17); con Esc, la disposición de antes si
        la orden la cambió. Lo provisional no se guarda; lo guardado sigue en el proyecto."""
        saved = getattr(self, "_saved", None)
        if not restore and not gate.is_geoblender_workspace(_workspace_of(context)):
            self._keep_previous()  # a la interfaz de Blender sin pasar por el conmutador
        self._clear(context)
        self.report({"INFO"}, tr("Profile closed: nothing has been saved") if saved is None  # type: ignore[attr-defined]
                    else tr("Profile «{name}» closed", name=saved[0]))
        if restore and self._previous and self._previous != self._target:
            restore_layout(context, self._previous)
        return {"CANCELLED"}

    def cancel(self, context: Any) -> None:
        """Blender cierra el modal desde fuera (otro fichero, quitar la extensión): sin traza, alzado ni texto en la barra. Blender llama
        también aquí al cerrar el diálogo de la orden, **después** de que su botón lanzara la orden en otra instancia (``docs/trampas.md``
        §5; T35): esa ventana no empezó nada y no quita nada."""
        if self in _RUNNING:
            self._clear(context)


class GEOBLENDER_OT_gis_draw_profile(_ProfileModal, bpy.types.Operator):
    """Profile of the surfaces along a polyline: choose the surfaces, click in plan to add vertices (L takes the line of a layer, Backspace removes the last) and see the elevation in the second view of «Design and profile»; Enter saves it and Esc closes it without saving anything"""

    bl_idname = DRAW_PROFILE
    bl_label = "Surface profile"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    surfaces: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_gis_profile_surface, name="Surfaces", description="Surfaces of the profile, with their version and status",
        options=_FIELD)
    show_other_surfaces: BoolProperty(  # type: ignore[valid-type]
        name="Other surfaces", description="Show the surfaces that were not marked when the dialog opened", default=False, options=_FIELD)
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
        project = current_project()
        if project is None:
            self.report({"ERROR"}, open_reason() or "")
            return {"CANCELLED"}
        version = scene_versions.active_version() or ""
        try:
            offered = prepare_surfaces(self, project, version)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        if not offered:
            self.report({"ERROR"}, tr("There are no surfaces in the project or in the active version for a profile"))
            return {"CANCELLED"}
        self._offered = offered
        from ..ui import commands

        title = commands.text(commands.catalog().commands[DRAW_PROFILE].label)
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=title,
                                                          confirm_text=tr("Draw the trace"))

    def draw(self, context: Any) -> None:
        draw_surfaces(self.layout, self.surfaces, self)
        draw_footer(self.layout, DRAW_PROFILE, tr("Draw the trace"), self, ("step_m",))

    def execute(self, context: Any) -> set[str]:
        """Empieza el dibujo con las superficies marcadas: comprueba su CRS y su datum, abre la disposición del alzado, pone la traza y el
        texto de la barra y el modal. Nada se escribe en el proyecto."""
        from ...reserves.surfaces import check_profile_references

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
            offered = getattr(self, "_offered", None) or offered_surfaces(project, version)
            chosen = chosen_surfaces(self.surfaces, offered)
            check_profile_references(chosen)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        if not chosen:
            self.report({"ERROR"}, tr("Choose at least one surface for the profile"))
            return {"CANCELLED"}
        remember_surfaces(project, version, chosen)
        self._begin(context, project, version, chosen)
        self._status(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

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
        from ...gis.profiles import nearest_line

        candidates = [(layer.name, layer.label, fid, name, line) for layer in line_layers(self._project) for fid, name, line in layer.lines]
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
                    self._step = step
                except (GeoblenderError, sqlite3.Error, OSError) as exc:
                    notice = error_text(exc) if isinstance(exc, GeoblenderError) else str(exc)
                    LOGGER.warning("No se pudo muestrear el perfil", exc_info=True)
        self._mark(None)
        self._show()
        self._plan()
        self._status(context, notice)

    def _finish(self, context: Any) -> None:
        """Intro: comprueba la traza y, si se puede guardar, abre «Guardar perfil» (:class:`GEOBLENDER_OT_gis_save_profile`); si no se puede
        (el proyecto en solo lectura, la versión activa no editable…), dice por qué y la herramienta sigue (UI-13). Nada se escribe aquí."""
        if len(self._points) < 2:
            self._status(context, tr("A profile needs at least two vertices"))
            return
        if self._profile is None:
            self._status(context, tr("The trace is not valid: change it before saving"))
            return
        reason = save_unavailable()
        if reason is not None:
            self._status(context, reason)
            return
        self._status(context, tr("Save profile: write its name in the dialog"))
        open_save_dialog(context)


def save_unavailable() -> str | None:
    """Por qué no se puede guardar ahora el perfil de la herramienta (UI-13; lo que dice el ``poll`` de «Guardar perfil»), en el idioma de
    Geoblender, o ``None`` si se puede: sin la herramienta con un perfil válido, sin proyecto o en solo lectura (``write_unavailable``) y,
    si va a la versión activa (alguna superficie es de ella o está congelada: D-7), con la versión no editable (RF-009-21). El perfil
    interactivo sigue funcionando en todos los casos. No lee el proyecto."""
    tool = running_tool()
    if tool is None or not getattr(tool, "_editing", False):
        return tr("Draw a profile with the profile tool first and press Enter")
    if tool._profile is None:
        return tr("The trace is not valid: change it before saving")
    reason = write_unavailable()
    if reason is not None:
        return reason
    if in_version(tool._chosen):
        return version_unavailable(PROFILE_VERSION)
    return None


def in_version(chosen: list[Any]) -> bool:
    """Si un perfil de las superficies ``chosen`` (``reserves.surfaces.ProfileSurface``) se guarda en la versión activa (D-7, DIFF-028c):
    alguna es de una versión o está congelada."""
    return any(surface.version_uid or str(surface.status) == "frozen" for surface in chosen)


def _has_screen(manager: Any) -> bool:
    """Si hay una pantalla donde abrir una ventana (no en un guion en segundo plano)."""
    return not bpy.app.background and manager is not None and bool(getattr(manager, "windows", ()))


def open_save_dialog(context: Any) -> None:
    """Abre «Guardar perfil» (el diálogo del nombre); sin pantalla, nada (aparte para que las pruebas lo sustituyan)."""
    if not _has_screen(getattr(context, "window_manager", None)):
        return
    try:
        bpy.ops.geoblender.gis_save_profile("INVOKE_DEFAULT")
    except RuntimeError:
        LOGGER.info("«Guardar perfil» no se ha abierto", exc_info=True)


def saved_text(stored: Any, version_code: str) -> str:
    """«Perfil guardado «Norte» del proyecto» o «… de la versión V01»: lo que dice la barra de estado de un perfil guardado abierto."""
    name = tr("Saved profile «{name}»", name=stored.name)
    where = tr("of the version {version}", version=version_code) if version_code else tr("of the project")
    return f"{name} {where}"


def _recompute_path() -> str:
    """Dónde está «Recalcular lo obsoleto» en los menús («Proyecto ▸ … ▸ Recalcular lo obsoleto»), en el idioma de Geoblender."""
    from ...core import i18n
    from ...core.catalog import search
    from ..ui import commands

    return search.path_text(commands.catalog(), RECOMPUTE_STALE, i18n.language())


def saved_status_text(saved: str, stale: str, *, notice: str = "", view: str = "") -> str:
    """El texto de la barra de estado con un perfil guardado abierto (UI-32): lo último que pasó, su nombre y su sitio, «Obsoleto» con su
    causa y lo que lo rehace (RF-028-06), las teclas de la vista del alzado (``view``; T40) y la tecla que lo cierra."""
    redo = tr("{path} redoes it", path=_recompute_path()) if stale else ""
    return " · ".join(part for part in (notice, saved, stale, redo, view, tr("Esc: close")) if part)


STATUS_MARGIN_PX = 20.0
"""Lo que se deja a cada lado de la barra de estado al medir lo que cabe en ella (px de pantalla; T40, T47)."""
STATUS_WINDOW_PX = 1920.0
"""El ancho de la ventana cuando no se sabe (``blender -b``, una prueba): el de la pantalla de referencia de IMGA."""


def _status_width(window: Any) -> float:
    """Lo que cabe en la barra de estado de ``window``, en px de pantalla: su ancho menos los márgenes."""
    try:
        width = float(getattr(window, "width", 0) or 0)
    except (ReferenceError, TypeError, ValueError):
        width = 0.0
    return (width if width > 0 else STATUS_WINDOW_PX) - 2.0 * STATUS_MARGIN_PX


def _shortened(text: str, fits: Any) -> str:
    """``text`` acortado por palabras con «…» hasta que ``fits`` lo acepta; si no cabe ni su primera palabra, ésta con «…»."""
    if fits(text):
        return text
    words = text.split(" ")
    for count in range(len(words) - 1, 0, -1):
        candidate = " ".join(words[:count]).rstrip(",;:·") + "…"
        if fits(candidate):
            return candidate
    return words[0].rstrip(",;:·") + "…"


def series_status_text(saved: str, stale: str, *, notice: str = "", view: str = "", width_px: float | None = None,
                       scale: float | None = None) -> str:
    """La barra de estado con un perfil de una serie abierto (spec 028, T47; UI-11, UI-28): lo último que pasó, el perfil con su «n de N»,
    «Obsoleto» en su **forma corta** si lo está (la causa, sin lo que la rehace, que va con la causa entera en el rótulo del alzado), las
    teclas y «Esc: cerrar». Si no cabe en ``width_px`` (px de pantalla, a la escala ``scale``; por defecto, la de la interfaz), se acorta
    la causa con «…» y, si aún no cabe, el nombre del perfil: nunca las teclas ni «Esc: cerrar»."""
    from .. import compat
    from ..ui import labels

    scale = compat.ui_scale() if scale is None else float(scale)
    room = _status_width(None) if width_px is None else float(width_px)
    close = tr("Esc: close")

    def joined(name: str, cause: str) -> str:
        return " · ".join(part for part in (notice, name, cause, view, close) if part)

    def fits_with(name: str, cause: str) -> bool:
        return labels.label_px(joined(name, cause), scale=scale) * scale <= room

    cause = _shortened(stale, lambda text: fits_with(saved, text)) if stale else ""
    name = saved if fits_with(saved, cause) else _shortened(saved, lambda text: fits_with(text, cause))
    return joined(name, cause)


class GEOBLENDER_OT_gis_save_profile(ProvenanceAwareOperator, bpy.types.Operator):
    """Save the profile drawn with the profile tool with a name: in the project or, if one of its surfaces belongs to the active version, in it"""

    bl_idname = SAVE_PROFILE
    bl_label = "Save surface profile…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}
    provenance_op_type = PROFILE

    profile_name: StringProperty(  # type: ignore[valid-type]
        name="Name", description="Name of the saved profile, such as «Profile north»", options=_FIELD)
    replace: BoolProperty(  # type: ignore[valid-type]
        name="Replace the saved one", description="Replace the profile or series saved with the same name in the same place: what it had is lost",
        default=False, options=_FIELD)
    from_dialog: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    """Lanzada por el botón «Guardar» de su diálogo (otra instancia, T35): como desde la interfaz (la puerta de la procedencia abre su diálogo)."""

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Con la herramienta de perfil abierta y un perfil válido, el proyecto en escritura y, si va a la versión activa, editable
        (UI-13: si no, dice por qué)."""
        reason = save_unavailable()
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El diálogo que pide el nombre (con uno propuesto) y dice dónde se guardará. Nada se escribe hasta guardar."""
        self.provenance_dialog = True
        tool = running_tool()
        try:
            refresh_saved(getattr(tool, "_project", None), scene_versions.active_version() or "")
        except (GeoblenderError, sqlite3.Error, OSError):
            LOGGER.warning("No se pudo leer lo guardado para avisar de sustituirlo", exc_info=True)
        if not self.profile_name.strip():  # el primero libre donde se guardará (T44; UI-21)
            shown = scene_versions.active()
            here = tool is not None and shown is not None and in_version(tool._chosen)
            self.profile_name = free_name("profile", shown.uid if here else "", _CHOICES.saved)
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=tr("Save profile"),
                                                          confirm_text=tr("Save"))

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "profile_name", text=tr("Name"), translate=False)
        tool = running_tool()
        if tool is None:
            return
        shown = scene_versions.active()
        here = in_version(tool._chosen) and shown is not None
        existing = saved_named(self.profile_name.strip(), shown.uid if here else "", _CHOICES.saved)
        if existing is not None:  # dice también dónde
            draw_replace(layout, self, existing, where_text(shown.code if here else ""))
        else:
            layout.label(text=tr("It is saved in the version {version}", version=shown.code) if here else tr("It is saved in the project"),
                         translate=False)
        draw_footer(layout, SAVE_PROFILE, tr("Save"), self, ("profile_name", "replace"), values={"from_dialog": True},
                    blocked=existing is not None and not self.replace)

    def execute(self, context: Any) -> set[str]:
        """Guarda el perfil de la herramienta con ``gis.profile_store.save_profile`` (RF-028-05): sus superficies y, si salió de una capa,
        la capa como entradas; en el proyecto o en la versión activa (``scope_for``, D-7), tras la puerta de la procedencia. Después la
        herramienta enseña lo guardado. Si algo falla, nada queda escrito y la herramienta sigue."""
        from ...gis import profile_store  # al usarlo: habilitar no lo carga

        if self.from_dialog:
            self.provenance_dialog = True
        tool = running_tool()
        reason = save_unavailable()
        if tool is None or reason is not None:
            self.report({"ERROR"}, reason or "")
            return {"CANCELLED"}
        name = self.profile_name.strip()
        if not name:
            self.report({"ERROR"}, tr("Write a name for the profile"))
            return {"CANCELLED"}
        project = tool._project
        surfaces = [profile_store.SurfaceInput(surface.shown, surface.uid,
                                               frozen=surface.revision_uid if str(surface.status) == "frozen" else None)
                    for surface in tool._chosen]
        layer = None if tool._source is None else profile_store.TraceLayer(tool._source[0], int(tool._source[1]))
        trace = None if layer is not None else np.array(tool._points, dtype=np.float64)
        version = scene_versions.active_version()
        try:
            uses = profile_store.profile_inputs(surfaces, layer)
            op_type, scope = profile_store.scope_for(project, uses, version)
            existing = saved_named(name, scope or "", profile_store.list_profiles(project, scope or ""))
            if existing is not None and not self.replace:
                self.report({"ERROR"}, refused_text(existing, where_text(_version_code_of(scope or ""))))
                return {"CANCELLED"}
            if ensure_ready(op_type, uses, report=self.report, dialog=self.provenance_dialog, version=scope) is None:
                return {"CANCELLED"}
            stored = profile_store.save_profile(project, name, surfaces, step_m=tool._step, trace=trace, trace_layer=layer,
                                                version=version)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        undo_watch.record(UndoKind.OPERATION, op_type)
        tool.view_saved(context, stored, None)
        self.report({"INFO"}, tr("Profile «{name}» saved: {text}", name=name, text=tool._saved_text))
        return {"FINISHED"}


class GEOBLENDER_OT_gis_open_profile(_ProfileModal, bpy.types.Operator):
    """Open a saved profile in the elevation of «Design and profile», as it was saved: if it is stale, it says why (Recompute the stale results redoes it)"""

    bl_idname = OPEN_PROFILE
    bl_label = "Open in the elevation"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER", "INTERNAL"}

    profile_name: StringProperty(name="Profile", options=_HIDDEN)  # type: ignore[valid-type]
    version_uid: StringProperty(name="Version", options=_HIDDEN)  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Con un proyecto abierto (también en solo lectura: no escribe)."""
        reason = open_reason()
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    section: IntProperty(name="Profile number", default=0, min=0, options=_HIDDEN)  # type: ignore[valid-type]

    def invoke(self, context: Any, event: Any) -> set[str]:
        return self.execute(context)

    def execute(self, context: Any) -> set[str]:
        """Lee el perfil guardado y su obsolescencia (``gis.profile_store.read_profile`` y ``profile_stale_text``) y lo enseña en el alzado
        con su traza en planta (RF-028-09, RF-028-06): lo guardado, sin recalcular; de una serie, su perfil ``section``. Esc lo cierra.
        Nada se escribe."""
        return self.open_saved(context, self.profile_name, self.version_uid, int(self.section))


# --- La serie, la exportación y «Abrir perfil…» (T12; RF-028-07, RF-028-08, RF-028-12, RF-028-23) ---------------------------------------


NONE = "NONE"
"""El elemento «—» de una lista vacía (con su porqué en la descripción)."""
FORMAT_ITEMS = (("CSV", "CSV", "One row per station with the chainage, X, Y and the elevation of each surface, for a spreadsheet"),
                ("DXF", "DXF", "The elevation of each profile at 1:1 and its trace in plan, for CAD (available with spec 023)"))
"""Los formatos de «Exportar perfiles…»: el CSV (T07) y el DXF, en gris hasta la spec 023 (T26; UI-13)."""
WRITABLE_FORMATS = frozenset({"CSV"})


@dataclass(eq=False)
class _Choices:
    """Lo leído del proyecto para las listas de los diálogos de la serie, la exportación y «Abrir perfil…» (listas vivas del módulo:
    Blender no copia lo que devuelve un ``items``)."""

    layers: list[tuple[str, str, str]] = field(default_factory=list)
    lines: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)
    axes: dict[tuple[str, int], tuple[str, np.ndarray]] = field(default_factory=dict)
    saved: tuple[Any, ...] = ()
    profiles: list[tuple[str, str, str]] = field(default_factory=list)
    sections: list[tuple[str, str, str]] = field(default_factory=list)
    picked: dict[str, tuple[str, str, int]] = field(default_factory=dict)
    area: list[tuple[str, str, str]] = field(default_factory=list)


_CHOICES = _Choices()


def _nothing(reason: str) -> list[tuple[str, str, str]]:
    return [(NONE, "—", reason)]


def refresh_axes(project: Any) -> None:
    """Vuelve a leer de ``project`` las capas de líneas y sus líneas para el eje de una serie (UI-04)."""
    _CHOICES.layers, _CHOICES.lines, _CHOICES.axes = [], {}, {}
    for layer in line_layers(project) if project is not None else ():
        if not layer.lines:
            continue
        _CHOICES.layers.append((layer.name, layer.label, tr("Layer of lines of the project")))
        _CHOICES.lines[layer.name] = [(str(fid), name, tr("Line {number} of «{layer}»", number=fid, layer=layer.label))
                                      for fid, name, _line in layer.lines]
        for fid, name, line in layer.lines:
            _CHOICES.axes[(layer.name, fid)] = (name, line)


def _version_text(item: Any) -> str:
    return tr("Of the project") if not item.version_uid else tr("Of the version {version}", version=item.version_code)


def refresh_saved(project: Any, version_uid: str) -> None:
    """Vuelve a leer los perfiles y las series guardados del proyecto y de la versión activa (``gis.profile_store.list_profiles``) para
    «Exportar perfiles…» (cada perfil o serie) y «Abrir perfil…» (cada perfil, también los de una serie por su PK; UI-04)."""
    from ...gis import profile_store  # al usarlo: habilitar no lo carga

    _CHOICES.saved, _CHOICES.profiles, _CHOICES.sections, _CHOICES.picked = (), [], [], {}
    if project is None:
        return
    _CHOICES.saved = profile_store.list_profiles(project, version_uid)
    for number, item in enumerate(_CHOICES.saved):
        suffix = f" ({item.version_code})" if item.version_uid else ""
        about = _version_text(item)
        count = len(item.sections)
        kind = (tr("Profile") if item.kind != "series" else tr("Series of 1 profile") if count == 1
                else tr("Series of {count} profiles", count=count))
        _CHOICES.profiles.append((f"P{number}", f"{item.name}{suffix}", f"{kind} · {about}"))
        _CHOICES.picked[f"P{number}"] = (item.name, item.version_uid, 0)
        for index, name in item.sections:
            identifier = f"P{number}S{index}"
            shown = f"{item.name} · {name}{suffix}" if item.kind == "series" else f"{item.name}{suffix}"
            _CHOICES.sections.append((identifier, shown, about))
            _CHOICES.picked[identifier] = (item.name, item.version_uid, int(index))


def axis_layer_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las capas de líneas del proyecto con alguna línea (el nombre sin el prefijo de su familia)."""
    return _CHOICES.layers or _nothing(tr("There are no layers of lines in the project: import one in Topography"))


def axis_line_items(self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las líneas de la capa elegida, por su nombre."""
    layer = str(getattr(self, "axis_layer", "") or "")
    if layer not in _CHOICES.lines and _CHOICES.layers:
        layer = _CHOICES.layers[0][0]
    return _CHOICES.lines.get(layer) or _nothing(tr("The layer has no line of a single part"))


def saved_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Los perfiles y las series guardados del proyecto y de la versión activa."""
    return _CHOICES.profiles or _nothing(_no_saved_text())


def export_target(project: Any, name: str, version_uid: str) -> Path:
    """El fichero que propone «Exportar perfiles…» para el perfil o la serie ``name`` guardados en ``version_uid`` (vacío: del proyecto):
    ``exports/<nombre>_<v01>.csv`` del proyecto o, en solo lectura, ese nombre en la carpeta personal (T12)."""
    from ...gis import provenance as gis_provenance

    item = next((saved for saved in _CHOICES.saved if (saved.name, saved.version_uid) == (name, version_uid)), None)
    code = f"_{item.version_code.lower()}" if item is not None and item.version_code else ""
    folder = Path(project.root, gis_provenance.EXPORTS_FOLDER) if project.writable else Path.home()
    return folder / f"{gis_provenance.dataset_slug(name)}{code}.csv"


def follow_choice(self: Any, _context: Any) -> None:
    """El ``update`` de la lista de «Exportar perfiles…» (T45; hallazgo 5 del H3; UI-21): al elegir otro perfil o una serie, el fichero
    propuesto pasa al de lo elegido (:func:`export_target`), salvo que la persona lo haya escrito a mano o elegido con el explorador (el
    fichero ya no es el último propuesto, ``proposed``): ese no se toca. Vacío, se vuelve a proponer. Solo cambia el diálogo."""
    shown = str(getattr(self, "filepath", "") or "")
    if (shown and shown != str(getattr(self, "proposed", "") or "")) or str(getattr(self, "profile_name", "") or "").strip():
        return
    found = _CHOICES.picked.get(str(getattr(self, "choice", "") or ""))
    project = current_project()
    if found is None or project is None:
        return
    target = str(export_target(project, found[0], found[1]))
    self.filepath = self.proposed = target


def section_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Cada perfil guardado y cada perfil de una serie guardada, por su PK."""
    return _CHOICES.sections or _nothing(_no_saved_text())


def _no_saved_text() -> str:
    """«No hay perfiles guardados…: Topografía ▸ Perfiles ▸ Perfil de superficies» (UI-13)."""
    from ...core import i18n
    from ...core.catalog import search
    from ..ui import commands

    path = search.path_text(commands.catalog(), DRAW_PROFILE, i18n.language())
    return tr("There are no saved profiles in the project or in the active version: {path}", path=path)


def _first_window() -> Any:
    manager = getattr(bpy.context, "window_manager", None)
    windows = list(getattr(manager, "windows", ()) or ())
    return windows[0] if windows else None


def _invoke_later(idname: str, window: Any, **values: Any) -> None:
    """Lanza ``idname`` con ``INVOKE_DEFAULT`` y ``values`` en ``window`` en cuanto acaba lo que corre (la confirmación de sustituir un
    fichero no se abre desde dentro de otra orden, ni el primer perfil de una serie recién creada); sin ventana, nada."""
    if window is None:
        return
    group, name = idname.split(".")

    def call() -> None:
        try:
            with bpy.context.temp_override(window=window):
                getattr(getattr(bpy.ops, group), name)("INVOKE_DEFAULT", **values)
        except (RuntimeError, TypeError, AttributeError, ReferenceError):
            LOGGER.warning("No se pudo lanzar %s después de la orden", idname, exc_info=True)

    bpy.app.timers.register(call, first_interval=0.0)


def _wrapped(layout: Any, text: str, *, alert: bool = False, icon: str = "NONE") -> None:
    """``text`` partido en etiquetas que caben en el diálogo (UI-28)."""
    from ..ui import labels

    column = layout.column(align=True)
    column.alert = alert
    for index, line in enumerate(labels.wrapped(text, labels.dialog_width(DIALOG_WIDTH), icon=icon != "NONE")):
        column.label(text=line, icon=icon if index == 0 else "NONE", translate=False)


CROSSINGS_ABOUT = ("Cross sections that cross within their half-width (a tight curve of the axis): none is trimmed or moved; shorten the "
                   "half-widths or lengthen the step if they must not touch")
"""La descripción del aviso de los cruces de la serie (lo que dice al desplegarlo; RF-028-08)."""


def crossings_text(crossings: Sequence[tuple[float, float]]) -> str:
    """El aviso de los cruces de una serie en una línea (RF-028-08; spec 028, T35: UI-01, UI-28, UI-34): «1 par de transversales se corta:
    P-0+050 y P-0+070» o «13 pares de transversales se cortan, de P-0+030 a P-0+090»."""
    from ...gis.profiles import pk_name

    if len(crossings) == 1:
        first, last = crossings[0]
        return tr("1 pair of cross sections crosses: {first} and {last}", first=pk_name(first), last=pk_name(last))
    pks = sorted({pk for pair in crossings for pk in pair})
    return tr("{count} pairs of cross sections cross, from {first} to {last}", count=len(crossings), first=pk_name(pks[0]),
              last=pk_name(pks[-1]))


def open_in_elevation(context: Any, name: str, version_uid: str, section: int) -> bool:
    """Abre en el alzado el perfil ``section`` de lo guardado ``name`` («Abrir en el alzado») en cuanto acaba la orden que corre (spec 028,
    T35; UI-24: al crear una serie se ve su primer perfil). Sin ventana (un guion en segundo plano), nada. Si lo pidió."""
    window = getattr(context, "window", None) or (None if bpy.app.background else _first_window())
    if window is None:
        return False
    _invoke_later(OPEN_PROFILE, window, profile_name=name, version_uid=version_uid, section=int(section))
    return True


class SeriesFormError(ValueError):
    """Lo que impide crear la serie con lo escrito en el diálogo (ya en el idioma de Geoblender)."""


@dataclass(frozen=True)
class _SeriesAsk:
    """Lo pedido en el diálogo de la serie, ya leído: el eje (capa, número, nombre y vértices), los números y el muestreo (0: el de la
    rejilla más fina)."""

    layer: str
    feature: int
    line_name: str
    axis: np.ndarray
    start_m: float
    spacing_m: float
    left_m: float
    right_m: float
    step_m: float


def _decimal(text: str, field_name: str, *, blank: float | None = None) -> float:
    from ...core.numbers import parse_decimal

    if blank is not None and not str(text).strip():
        return blank
    return parse_decimal(str(text), obj=tr("Profile series"), field=field_name)


class GEOBLENDER_OT_gis_create_profile_series(ProvenanceAwareOperator, bpy.types.Operator):
    """Profiles every N m along an axis"""

    bl_idname = SERIES_COMMAND
    bl_label = "Profile series…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}
    provenance_op_type = PROFILE_VERSION

    series_name: StringProperty(  # type: ignore[valid-type]
        name="Name", description="Name of the saved series, such as «Series of the north axis»", options=_FIELD)
    axis_layer: EnumProperty(  # type: ignore[valid-type]
        name="Axis layer", description="Layer of lines of the project with the axis", items=axis_layer_items, options=_FIELD)
    axis_line: EnumProperty(  # type: ignore[valid-type]
        name="Axis", description="Line of the layer that is the axis of the series", items=axis_line_items, options=_FIELD)
    start_m: StringProperty(  # type: ignore[valid-type]
        name="Initial chainage (m)", description="Chainage along the axis of the first cross section", default="0", options=_FIELD)
    spacing_m: StringProperty(  # type: ignore[valid-type]
        name="Step (m)", description="Distance along the axis between two cross sections", default="20", options=_FIELD)
    left_m: StringProperty(  # type: ignore[valid-type]
        name="Half-width to the left (m)", description="Length of each cross section to the left of the axis, looking along it", default="25",
        options=_FIELD)
    right_m: StringProperty(  # type: ignore[valid-type]
        name="Half-width to the right (m)", description="Length of each cross section to the right of the axis, looking along it",
        default="25", options=_FIELD)
    longitudinal: BoolProperty(  # type: ignore[valid-type]
        name="Longitudinal profile", description="Also the profile along the axis itself", default=False, options=_FIELD)
    surfaces: CollectionProperty(  # type: ignore[valid-type]
        type=GEOBLENDER_PG_gis_profile_surface, name="Surfaces", description="Surfaces of the profile, with their version and status",
        options=_FIELD)
    show_other_surfaces: BoolProperty(  # type: ignore[valid-type]
        name="Other surfaces", description="Show the surfaces that were not marked when the dialog opened", default=False, options=_FIELD)
    step_m: StringProperty(  # type: ignore[valid-type]
        name="Sampling step (m)", description="Distance between stations of each profile (empty: the step of the finest grid chosen)",
        default="", options=_FIELD)
    show_advanced: BoolProperty(  # type: ignore[valid-type]
        name="Advanced", description="Show the sampling step", default=False, options=_FIELD)
    show_crossings: BoolProperty(  # type: ignore[valid-type]
        name="Crossings", description=CROSSINGS_ABOUT, default=False, options=_FIELD)
    replace: BoolProperty(  # type: ignore[valid-type]
        name="Replace the saved one", description="Replace the profile or series saved with the same name in the same place: what it had is lost",
        default=False, options=_FIELD)
    from_dialog: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    """Lanzada por el botón «Crear la serie» de su diálogo (otra instancia, T35): como desde la interfaz."""

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Lo de toda orden que escribe (proyecto en escritura y versión activa editable) y, además, una capa de líneas en el proyecto de
        donde tomar el eje: sin ella, en gris con su motivo (T44; UI-13), no un error al pulsarla."""
        reason = series_unavailable()
        if reason:
            cls.poll_message_set(reason)
            return False
        return True

    def invoke(self, context: Any, event: Any) -> set[str]:
        """El diálogo: el eje de listas (la primera capa y su primera línea, propuestas), los números, las superficies (las de la versión
        activa, propuestas) y lo avanzado plegado; abajo, cuántos perfiles saldrán y los cruces (UI-24). Nada se escribe hasta crear."""
        self.provenance_dialog = True
        project = current_project()
        if project is None:
            self.report({"ERROR"}, open_reason() or "")
            return {"CANCELLED"}
        version = scene_versions.active_version() or ""
        try:
            offered = prepare_surfaces(self, project, version)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        refresh_axes(project)
        if not _CHOICES.layers:
            self.report({"ERROR"}, axis_layer_items(self, context)[0][2])
            return {"CANCELLED"}
        try:
            refresh_saved(project, version)  # para avisar de sustituir una guardada (T35)
        except (GeoblenderError, sqlite3.Error, OSError):
            LOGGER.warning("No se pudo leer lo guardado para avisar de sustituirlo", exc_info=True)
        if not offered:
            self.report({"ERROR"}, tr("There are no surfaces in the project or in the active version for a profile"))
            return {"CANCELLED"}
        self._offered = offered
        if str(getattr(self, "axis_layer", "") or "") not in _CHOICES.lines:
            self.axis_layer = _CHOICES.layers[0][0]
        lines = _CHOICES.lines[str(self.axis_layer)]
        if str(getattr(self, "axis_line", "") or "") not in {identifier for identifier, _label, _about in lines}:
            self.axis_line = lines[0][0]
        if not self.series_name.strip():  # el primero libre donde se guardará con lo propuesto (T44; UI-21)
            shown = scene_versions.active()
            try:
                here = shown is not None and in_version(self._chosen())
            except (GeoblenderError, sqlite3.Error, OSError):
                here = False
            self.series_name = free_name("series", shown.uid if here else "", _CHOICES.saved)
        from ..ui import commands

        title = commands.text(commands.catalog().commands[SERIES_COMMAND].label)
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=title,
                                                          confirm_text=tr("Create the series"))

    # --- Lo pedido ---------------------------------------------------------------------------------------------------------------

    def _ask(self) -> _SeriesAsk:
        """Lo escrito en el diálogo, leído y comprobado (UI-09: con el campo y el valor); ``SeriesFormError`` o el ``GeoblenderError``
        de un número mal escrito si no vale."""
        layer = str(self.axis_layer or "")
        if layer not in _CHOICES.lines and _CHOICES.layers:
            layer = _CHOICES.layers[0][0]
        try:
            feature = int(str(self.axis_line))
        except ValueError:
            raise SeriesFormError(tr("Choose the line of the axis")) from None
        found = _CHOICES.axes.get((layer, feature))
        if found is None:
            raise SeriesFormError(tr("Choose the line of the axis"))
        start = _decimal(self.start_m, tr("Initial chainage (m)"))
        spacing = _decimal(self.spacing_m, tr("Step (m)"))
        left, right = _decimal(self.left_m, tr("Half-width to the left (m)")), _decimal(self.right_m, tr("Half-width to the right (m)"))
        step = _decimal(self.step_m, tr("Sampling step (m)"), blank=0.0)
        if spacing <= 0.0:
            raise SeriesFormError(tr("Profile series: the step must be more than 0 m, not {value} m; no series has been created",
                                     value=self.spacing_m.strip()))
        if left < 0.0 or right < 0.0 or left + right == 0.0:
            raise SeriesFormError(tr("Profile series: the half-widths must be 0 m or more and not both 0 m (left {left} m, right {right} m); "
                                     "no series has been created", left=self.left_m.strip(), right=self.right_m.strip()))
        if step < 0.0:
            raise SeriesFormError(tr("Profile series: the sampling step must be 0 m or more, not {value} m; no series has been created",
                                     value=self.step_m.strip()))
        return _SeriesAsk(layer, feature, found[0], found[1], start, spacing, left, right, step)

    def _preview(self, ask: _SeriesAsk) -> Any:
        """La serie que saldría (``gis.profiles.series``): sus transversales y sus cruces; el eje que no vale, ``SeriesFormError`` con su
        motivo (RF-028-03). No escribe nada."""
        from ...gis.profiles import series, validate_trace

        project = current_project()
        window = None if project is None else project.record.window
        rejection = validate_trace(ask.axis, window, layer=layer_label(ask.layer), line=ask.feature)
        if rejection is not None:
            raise SeriesFormError(rejection.reason)
        return series(ask.axis, ask.start_m, ask.spacing_m, ask.left_m, ask.right_m, longitudinal=bool(self.longitudinal))

    def _chosen(self) -> list[Any]:
        project = current_project()
        offered = getattr(self, "_offered", None) or offered_surfaces(project, scene_versions.active_version() or "")
        return chosen_surfaces(self.surfaces, offered)

    # --- El diálogo --------------------------------------------------------------------------------------------------------------

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "series_name", text=tr("Name"), translate=False)
        box = layout.box()  # el eje y sus transversales, juntos (T40: sin título aparte, para que quepa a 1,5556; UI-01, UI-26)
        box.prop(self, "axis_layer", text=tr("Axis layer"), translate=False)
        box.prop(self, "axis_line", text=tr("Axis"), translate=False)
        box.prop(self, "start_m", text=tr("Initial chainage (m)"), translate=False)
        box.prop(self, "spacing_m", text=tr("Step (m)"), translate=False)
        box.prop(self, "left_m", text=tr("Half-width to the left (m)"), translate=False)
        box.prop(self, "right_m", text=tr("Half-width to the right (m)"), translate=False)
        box.prop(self, "longitudinal", text=tr("Longitudinal profile"), translate=False)
        draw_surfaces(layout.box(), self.surfaces, self)
        shown = bool(self.show_advanced or str(self.step_m).strip())
        fold = layout.box()
        fold.row().prop(self, "show_advanced", text=tr("Advanced"), icon="TRIA_DOWN" if shown else "TRIA_RIGHT", emboss=False,
                        translate=False)
        if shown:
            fold.prop(self, "step_m", text=tr("Sampling step (m)"), translate=False)
        existing = self._draw_summary(layout.box())
        draw_footer(layout, SERIES_COMMAND, tr("Create the series"), self,
                    ("series_name", "axis_layer", "axis_line", "start_m", "spacing_m", "left_m", "right_m", "longitudinal", "step_m", "replace"),
                    values={"from_dialog": True}, blocked=existing is not None and not self.replace)

    def _draw_summary(self, layout: Any) -> Any | None:
        """Lo que hará «Crear la serie», dicho antes (UI-24, UI-18): cuántos perfiles saldrán, los PK que se cortan (RF-028-08: en una
        línea, plegable con lo que hacer y cada par; T35), dónde se guarda y, si ya hay una con ese nombre ahí, qué se pierde y la casilla de
        sustituirla (UI-15, UI-20); lo que impide crearla, en rojo. Devuelve lo guardado que sustituiría (``None``: nada)."""
        try:
            ask = self._ask()
            found = self._preview(ask)
        except (GeoblenderError, SeriesFormError) as exc:
            _wrapped(layout, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc), alert=True, icon="ERROR")
            return None
        count = len(found.profiles)
        if found.longitudinal is not None:
            text = (tr("1 cross section and the longitudinal profile will be created") if count == 1
                    else tr("{count} cross sections and the longitudinal profile will be created", count=count))
        elif count == 1:
            text = tr("1 cross section will be created")
        else:
            text = tr("{count} cross sections will be created", count=count)
        layout.label(text=text, translate=False)
        if found.crossings:
            from ...gis.profiles import pk_name

            column = layout.column(align=True)
            column.alert = True
            opened = bool(self.show_crossings)
            column.prop(self, "show_crossings", text=crossings_text(found.crossings), icon="TRIA_DOWN" if opened else "TRIA_RIGHT",
                        emboss=False, translate=False)
            if opened:
                _wrapped(column, tr("Cross sections that cross within their half-width (a tight curve of the axis): none is trimmed or moved; "
                                    "shorten the half-widths or lengthen the step if they must not touch"))  # CROSSINGS_ABOUT
                _wrapped(column, "; ".join(f"{pk_name(a)} / {pk_name(b)}" for a, b in found.crossings))
        shown = scene_versions.active()
        try:
            here = in_version(self._chosen()) and shown is not None
        except (GeoblenderError, sqlite3.Error, OSError):
            here = False
        existing = saved_named(self.series_name.strip(), shown.uid if here else "", _CHOICES.saved)
        if existing is not None:  # dice también dónde
            draw_replace(layout, self, existing, where_text(shown.code if here else ""))
        else:
            layout.label(text=tr("It is saved in the version {version}", version=shown.code) if here else tr("It is saved in the project"),
                         translate=False)
        return existing

    # --- Crear -------------------------------------------------------------------------------------------------------------------

    def execute(self, context: Any) -> set[str]:
        """Guarda la serie (``gis.profile_store.save_series``, RF-028-07): el eje como la línea de su capa (una entrada más), las superficies
        marcadas y los números del diálogo, en el proyecto o en la versión activa (``scope_for``, D-7) tras la puerta de la procedencia. Los
        cruces se avisan y no se recorta nada (RF-028-08); lo que no vale se rechaza con su campo y su valor y no escribe nada."""
        from ...gis import profile_store  # al usarlo: habilitar no lo carga
        from ...gis.messages import render
        from ...reserves.surfaces import check_profile_references, surface_source

        if self.from_dialog:
            self.provenance_dialog = True
        project = current_project()
        reason = write_unavailable() if project is not None else (open_reason() or "")
        if project is None or reason is not None:
            self.report({"ERROR"}, reason or "")
            return {"CANCELLED"}
        if not _CHOICES.axes:
            refresh_axes(project)
        version = scene_versions.active_version() or ""
        try:
            ask = self._ask()
            found = self._preview(ask)
            chosen = self._chosen()
            if not chosen:
                raise SeriesFormError(tr("Choose at least one surface for the profile"))
            check_profile_references(chosen)
            step = ask.step_m
            if step <= 0.0:
                grids = [surface_source(project, surface.ref, version_uid=version).header.grid for surface in chosen]
                step = min(min(float(grid.dx), float(grid.dy)) for grid in grids)
            name = self.series_name.strip()
            if not name:
                raise SeriesFormError(tr("Write a name for the series"))
            surfaces = [profile_store.SurfaceInput(surface.shown, surface.uid,
                                                   frozen=surface.revision_uid if str(surface.status) == "frozen" else None)
                        for surface in chosen]
            layer = profile_store.TraceLayer(ask.layer, ask.feature)
            uses = profile_store.profile_inputs(surfaces, layer)
            op_type, scope = profile_store.scope_for(project, uses, version or None)
            existing = saved_named(name, scope or "", profile_store.list_profiles(project, scope or ""))
            if existing is not None and not self.replace:
                raise SeriesFormError(refused_text(existing, where_text(_version_code_of(scope or ""))))
            if ensure_ready(op_type, uses, report=self.report, dialog=self.provenance_dialog, version=scope) is None:
                return {"CANCELLED"}
            stored = profile_store.save_series(project, name, surfaces, step_m=step, start_m=ask.start_m, spacing_m=ask.spacing_m,
                                               left_m=ask.left_m, right_m=ask.right_m, longitudinal=bool(self.longitudinal),
                                               axis_layer=layer, version=version or None)
        except SeriesFormError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        undo_watch.record(UndoKind.OPERATION, op_type)
        remember_surfaces(project, version, chosen)
        if found.crossings:
            from ...core import i18n
            from ...gis.profiles import pk_name

            pairs = "; ".join(f"{pk_name(a)} / {pk_name(b)}" for a, b in found.crossings)
            self.report({"WARNING"}, render("gis.profile_series_crossings", language=i18n.language(), value=pairs))
        where = (tr("in the version {version}", version=_version_code_of(stored.version_uid)) if stored.version_uid
                 else tr("in the project"))
        count = len(stored.sections)
        self.report({"INFO"}, tr("Profile series «{name}» saved {where}: 1 profile along «{line}»", name=name, where=where, line=ask.line_name)
                    if count == 1 else tr("Profile series «{name}» saved {where}: {count} profiles along «{line}»", name=name, where=where,
                                          count=count, line=ask.line_name))
        if stored.sections:  # UI-24: se ve lo creado, su primer perfil con dato en el alzado (T47); sin ninguno, el primero y el aviso
            section, notice = opened_section(stored)
            if notice:
                self.report({"WARNING"}, notice)
            open_in_elevation(context, name, str(stored.version_uid), section)
        return {"FINISHED"}



def _version_code_of(version_uid: str) -> str:
    """El código de la versión ``version_uid`` si es la activa (la de una serie recién guardada); si no, el uid."""
    shown = scene_versions.active()
    return str(shown.code) if shown is not None and shown.uid == version_uid else version_uid


class GEOBLENDER_OT_gis_export_profiles(bpy.types.Operator):
    """Profiles to DXF or CSV"""

    bl_idname = EXPORT_PROFILES
    bl_label = "Export profiles…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    choice: EnumProperty(  # type: ignore[valid-type]
        name="Profile", description="Saved profile or series of profiles to export", items=saved_items, options=_FIELD,
        update=follow_choice)
    profile_name: StringProperty(  # type: ignore[valid-type]
        name="Profile name", description="Name of the saved profile or series (from a script; empty: the one chosen in the list)",
        options={"SKIP_SAVE"})
    version_uid: StringProperty(options=_HIDDEN)  # type: ignore[valid-type]
    file_format: EnumProperty(  # type: ignore[valid-type]
        name="Format", description="Format of the file", items=FORMAT_ITEMS, default="CSV", options=_FIELD)
    filepath: StringProperty(  # type: ignore[valid-type]
        name="File", description="File to write (never over an input of the project)", subtype="FILE_PATH", options={"SKIP_SAVE"})
    # El último fichero propuesto (T45): mientras ``filepath`` sea él, sigue a lo elegido en la lista (:func:`follow_choice`).
    proposed: StringProperty(options=_HIDDEN)  # type: ignore[valid-type]
    overwrite: BoolProperty(  # type: ignore[valid-type]
        name="Replace", description="Replace the file if it already exists", options=_FIELD)
    confirm: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    interactive: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Con un proyecto abierto, también en solo lectura y con la versión superada: exportar no escribe en el proyecto (RF-028-23)."""
        reason = open_reason()
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Con ``confirm``, la ventana de sustituir el fichero que ya existe. Si no, la lista de lo guardado (sin nada, dice por qué y no
        abre nada) y el diálogo: qué exportar, el formato (el DXF, en gris), el fichero (``exports/`` del proyecto o, en solo lectura, la
        carpeta personal) y cuántos perfiles saldrán."""
        self.interactive = getattr(context, "window", None) is not None
        if self.confirm:  # un diálogo de Geoblender, no el de ``invoke_confirm``: su «Cancelar», en el idioma de Geoblender (T35, UI-34)
            self.overwrite = True
            return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=tr("Replace the file"),
                                                              confirm_text=tr("Replace"))
        project = current_project()
        if project is None:
            self.report({"ERROR"}, open_reason() or "")
            return {"CANCELLED"}
        try:
            refresh_saved(project, scene_versions.active_version() or "")
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        if not _CHOICES.profiles:
            self.report({"ERROR"}, _no_saved_text())
            return {"CANCELLED"}
        if str(getattr(self, "choice", "") or "") not in _CHOICES.picked:
            self.choice = _CHOICES.profiles[0][0]
        if not self.filepath:
            self.filepath = self.proposed = str(self._default_target(project))
        from ..ui import commands

        title = commands.text(commands.catalog().commands[EXPORT_PROFILES].label)
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=title,
                                                          confirm_text=tr("Export the profiles"))

    def _picked(self) -> tuple[str, str]:
        """El perfil o la serie elegidos: el nombre de un guion (``profile_name``) o el de la lista."""
        if self.profile_name.strip():
            return self.profile_name.strip(), str(self.version_uid)
        found = _CHOICES.picked.get(str(self.choice or ""))
        if found is None:
            raise SeriesFormError(tr("Choose the profile or the series to export"))
        return found[0], found[1]

    def _default_target(self, project: Any) -> Path:
        name, version = self._picked()
        return export_target(project, name, version)

    def draw(self, context: Any) -> None:
        layout = self.layout
        if self.confirm:
            _wrapped(layout, tr("«{file}» already exists: replace it?", file=Path(self.filepath).name), icon="ERROR")
            draw_footer(layout, EXPORT_PROFILES, tr("Replace"), self, ("profile_name", "version_uid", "file_format", "filepath"),
                        values={"overwrite": True, "interactive": True, "confirm": False})
            return
        layout.use_property_split = True
        layout.prop(self, "choice", text=tr("Profile"), translate=False)
        row = layout.row(align=True)
        row.prop_enum(self, "file_format", value="CSV")
        sub = row.row(align=True)
        sub.enabled = False
        sub.prop_enum(self, "file_format", value="DXF")
        layout.label(text=tr("DXF: available with spec 023"), translate=False)
        layout.prop(self, "filepath", text=tr("File"), translate=False)
        layout.prop(self, "overwrite", text=tr("Replace"), translate=False)
        try:
            name, version = self._picked()
        except SeriesFormError:
            name, version = "", ""
        item = next((saved for saved in _CHOICES.saved if (saved.name, saved.version_uid) == (name, version)), None)
        if item is not None:
            count = len(item.sections)
            layout.label(text=tr("1 profile will be exported") if count == 1 else tr("{count} profiles will be exported", count=count),
                         translate=False)
        draw_footer(layout, EXPORT_PROFILES, tr("Export the profiles"), self,
                    ("choice", "profile_name", "version_uid", "file_format", "filepath", "overwrite"),
                    values={"interactive": bool(self.interactive)})

    def execute(self, context: Any) -> set[str]:
        """Escribe el CSV del perfil o la serie elegidos (``gis.profile_store.export_profile_csv``, RF-028-12): lo guardado, sin cambiar
        nada del proyecto. El destino se comprueba antes (la guarda de la 008: nunca sobre una entrada ni, dentro del proyecto, fuera de
        ``exports/``); sobre un fichero que ya existe, solo con «Sustituir» (desde la interfaz, se pregunta). El DXF, con la spec 023."""
        from ...gis import profile_store  # al usarlo: habilitar no lo carga
        from ...gis.messages import GisError

        project = current_project()
        if project is None:
            self.report({"ERROR"}, open_reason() or "")
            return {"CANCELLED"}
        if self.file_format not in WRITABLE_FORMATS:
            self.report({"ERROR"}, tr("DXF: available with spec 023"))
            return {"CANCELLED"}
        shown = self.filepath.strip()
        name, version = self.profile_name.strip(), str(self.version_uid)
        try:
            if not _CHOICES.picked and not self.profile_name.strip():
                refresh_saved(project, scene_versions.active_version() or "")
            name, version = self._picked()
            if not shown:
                raise SeriesFormError(tr("Choose the file to export to"))
            target = profile_store.export_profile_csv(project, name, Path(bpy.path.abspath(shown)), version_uid=version,
                                                      read_only=read_only_dirs(), overwrite=bool(self.overwrite))
        except SeriesFormError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        except GisError as exc:
            window = getattr(context, "window", None) or _first_window()
            if exc.code == "gis.export_target_exists" and self.interactive and window is not None:
                self.report({"WARNING"}, error_text(exc))
                _invoke_later(EXPORT_PROFILES, window, confirm=True, profile_name=name, version_uid=version, file_format=self.file_format,
                              filepath=shown)
            else:
                self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, tr("Profiles of «{name}» exported to «{file}»", name=name, file=target.name))
        return {"FINISHED"}


class GEOBLENDER_OT_gis_open_saved_profile(_ProfileModal, bpy.types.Operator):
    """Open a saved profile of the project or of the active version in the elevation of «Design and profile»; each profile of a series, by its chainage"""

    bl_idname = OPEN_SAVED_PROFILE
    bl_label = "Open profile…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    choice: EnumProperty(  # type: ignore[valid-type]
        name="Profile", description="Saved profile, or profile of a saved series by its chainage", items=section_items, options=_FIELD)
    profile_name: StringProperty(options=_HIDDEN)  # type: ignore[valid-type]
    version_uid: StringProperty(options=_HIDDEN)  # type: ignore[valid-type]
    section: IntProperty(name="Profile number", default=0, min=0, options=_HIDDEN)  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Con un proyecto abierto (también en solo lectura y con la versión superada: no escribe)."""
        reason = open_reason()
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    def invoke(self, context: Any, event: Any) -> set[str]:
        """La lista de los perfiles guardados del proyecto y de la versión activa, cada perfil de una serie por su PK (UI-04); sin ninguno,
        dice por qué y no abre nada (UI-13)."""
        project = current_project()
        if project is None:
            self.report({"ERROR"}, open_reason() or "")
            return {"CANCELLED"}
        try:
            refresh_saved(project, scene_versions.active_version() or "")
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        if not _CHOICES.sections:
            self.report({"ERROR"}, _no_saved_text())
            return {"CANCELLED"}
        if str(getattr(self, "choice", "") or "") not in _CHOICES.picked:
            self.choice = _CHOICES.sections[0][0]
        from ..ui import commands

        title = commands.text(commands.catalog().commands[OPEN_SAVED_PROFILE].label)
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=title,
                                                          confirm_text=tr("Open the profile"))

    def draw(self, context: Any) -> None:
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "choice", text=tr("Profile"), translate=False)
        _wrapped(layout, tr("It opens in the elevation of «Design and profile» as it was saved; Esc closes it"))
        draw_footer(layout, OPEN_SAVED_PROFILE, tr("Open the profile"), self, ("choice", "profile_name", "version_uid", "section"))

    def execute(self, context: Any) -> set[str]:
        """Abre el elegido en el alzado (lo de «Abrir en el alzado», ``open_saved``): el de un guion (``profile_name``, ``version_uid`` y
        ``section``) o el de la lista. Nada se escribe."""
        if self.profile_name.strip():
            return self.open_saved(context, self.profile_name.strip(), str(self.version_uid), int(self.section))
        found = _CHOICES.picked.get(str(self.choice or ""))
        if found is None:
            self.report({"ERROR"}, _no_saved_text())
            return {"CANCELLED"}
        return self.open_saved(context, found[0], found[1], found[2])


# --- El área entre dos superficies del perfil abierto (spec 028, T40; RF-028-14, P3) ------------------------------------------------------


def _scrolls(event: Any) -> bool:
    """Si ``event`` (la rueda) lleva Mayús o Ctrl, uno solo y sin Alt ni la tecla del sistema: el desplazamiento vertical del alzado
    (:data:`SCROLL_KEYS`; T42)."""
    shift, ctrl = bool(getattr(event, "shift", False)), bool(getattr(event, "ctrl", False))
    others = any(bool(getattr(event, name, False)) for name in ("alt", "oskey"))
    return shift != ctrl and not others


def _modified(event: Any) -> bool:
    """Si ``event`` lleva Mayús, Ctrl, Alt o la tecla del sistema (las teclas de la vista del alzado van sin ellas: Ctrl+V o Mayús+A
    siguen siendo de Blender)."""
    return any(bool(getattr(event, name, False)) for name in ("shift", "ctrl", "alt", "oskey"))


def area_unavailable() -> str | None:
    """Por qué no se puede pedir ahora el área entre dos superficies (UI-13; lo que dice el ``poll`` de «Área entre dos superficies del
    perfil…» y la tecla ``A``), en el idioma de Geoblender, o ``None`` si se puede: sin un perfil en el alzado (la herramienta con una traza
    válida o un perfil guardado abierto) o con un perfil de una sola superficie. No lee el proyecto."""
    from ...core import i18n
    from ...core.catalog import search
    from ..ui import commands

    tool = running_tool()
    profile = None if tool is None else tool._profile
    if profile is None:
        if tool is not None and getattr(tool, "_editing", False):
            return tr("Draw the trace of the profile first: the area is measured between two of its surfaces")
        return tr("Open a profile in the elevation first: {path}", path=search.path_text(commands.catalog(), DRAW_PROFILE, i18n.language()))
    if len(profile.names) < 2:
        return tr("The profile has a single surface («{surface}»): the area needs two; draw or save it with another surface",
                  surface=profile.names[0] if profile.names else "")
    return None


def open_area_dialog(context: Any) -> None:
    """Abre «Área entre dos superficies del perfil…»; sin pantalla, nada (aparte para que las pruebas lo sustituyan)."""
    if not _has_screen(getattr(context, "window_manager", None)):
        return
    try:
        bpy.ops.geoblender.gis_profile_area("INVOKE_DEFAULT")
    except RuntimeError:
        LOGGER.info("«Área entre dos superficies» no se ha abierto", exc_info=True)


@dataclass(frozen=True)
class AreaResult:
    """El área (m², CALCULADO) de la superficie ``second`` del perfil por encima y por debajo de ``first`` (los nombres, para una persona),
    tal como la da ``gis.profiles.area_between``, y si alguno de los dos tiene tramos sin dato (``holes``), que no cuentan (RF-028-04)."""

    above_m2: float
    below_m2: float
    first: str
    second: str
    holes: bool


def area_result(first: int, second: int, profile: Profile | None = None) -> AreaResult:
    """El área entre las superficies número ``first`` y ``second`` de ``profile`` (por defecto, el del alzado abierto) con
    ``gis.profiles.area_between`` (RF-028-14): la orden no calcula. La misma superficie dos veces, o una que el perfil no tiene, el
    ``GeoblenderError`` del dominio; sin perfil, ``ValueError``. Nada se escribe."""
    from ...gis.profiles import area_between

    if profile is None:
        tool = running_tool()
        profile = None if tool is None else tool._profile
    if profile is None:
        raise ValueError("no hay ningún perfil en el alzado")
    above, below = area_between(profile, int(first), int(second))
    z = np.asarray(profile.z, dtype=np.float64)
    holes = bool(np.isnan(z[int(first)]).any() or np.isnan(z[int(second)]).any())
    return AreaResult(above, below, str(profile.names[int(first)]), str(profile.names[int(second)]), holes)


def area_texts(result: AreaResult) -> tuple[str, str]:
    """Lo que dice el área (UI-03, UI-07): «‹segunda› por encima de ‹primera›: 1 234,56 m² [CAL]» y lo mismo por debajo, en m² con dos
    decimales y coma (``core.magnitudes``)."""
    from ...core import magnitudes

    return (tr("«{second}» above «{first}»: {area} [CAL]", second=result.second, first=result.first,
               area=magnitudes.format("area", result.above_m2)),
            tr("«{second}» below «{first}»: {area} [CAL]", second=result.second, first=result.first,
               area=magnitudes.format("area", result.below_m2)))


def area_surface_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las superficies del perfil del alzado, por su nombre para una persona y su número en él (UI-04)."""
    return _CHOICES.area or _nothing(area_unavailable() or "")


def refresh_area_surfaces() -> None:
    """Vuelve a leer las superficies del perfil del alzado para las listas del área (listas vivas del módulo)."""
    tool = running_tool()
    profile = None if tool is None else tool._profile
    names = () if profile is None else profile.names
    _CHOICES.area = [(str(index), str(name), tr("Surface {number} of the profile", number=index + 1)) for index, name in enumerate(names)]


class GEOBLENDER_OT_gis_profile_area(bpy.types.Operator):
    """Area between two surfaces of the profile open in the elevation, above and below the first (CALCULATED); nothing is written in the project"""

    bl_idname = AREA_COMMAND
    bl_label = "Area between two surfaces of the profile…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    first_surface: EnumProperty(  # type: ignore[valid-type]
        name="First surface", description="Surface of the profile from which the area is measured, above and below it",
        items=area_surface_items, options=_FIELD)
    second_surface: EnumProperty(  # type: ignore[valid-type]
        name="Second surface", description="Surface of the profile whose area above and below the first is measured",
        items=area_surface_items, options=_FIELD)

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Con un perfil de dos superficies o más en el alzado (UI-13: si no, dice por qué)."""
        reason = area_unavailable()
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    def invoke(self, context: Any, event: Any) -> set[str]:
        """La ventana: las dos superficies (la primera y la segunda del perfil, propuestas) y el área, que se ve al cambiarlas. Nada se
        escribe."""
        from ..ui import commands

        reason = area_unavailable()
        if reason is not None:
            self.report({"ERROR"}, reason)
            return {"CANCELLED"}
        refresh_area_surfaces()
        self.first_surface, self.second_surface = "0", "1"
        title = commands.text(commands.catalog().commands[AREA_COMMAND].label)
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=title)

    def _picked(self) -> tuple[int, int]:
        return int(str(self.first_surface)), int(str(self.second_surface))

    def draw(self, context: Any) -> None:
        layout = self.layout
        tool = running_tool()
        if tool is not None and tool._profile is not None:
            _wrapped(layout, tool._note())
        layout.use_property_split = True
        layout.prop(self, "first_surface", text=tr("First surface"), translate=False)
        layout.prop(self, "second_surface", text=tr("Second surface"), translate=False)
        box = layout.box()
        try:
            result = area_result(*self._picked())
        except GeoblenderError as exc:
            _wrapped(box, error_text(exc), alert=True, icon="ERROR")
        except (ValueError, IndexError):
            _wrapped(box, area_unavailable() or "", alert=True, icon="ERROR")
        else:
            for text in area_texts(result):
                _wrapped(box, text)
            if result.holes:
                _wrapped(box, tr("The stretches without data in either of the two are not counted"))
        _wrapped(layout, tr("Calculated with the elevations of the profile at its stations; nothing is written in the project"))
        layout.row().template_popup_confirm("", text="", cancel_text=tr("Close"), translate=False)

    def execute(self, context: Any) -> set[str]:
        """Dice el área (un guion o F3; la ventana no lo necesita: la enseña al elegir): la segunda por encima y por debajo de la primera,
        CALCULADO. Nada se escribe."""
        reason = area_unavailable()
        if reason is not None:
            self.report({"ERROR"}, reason)
            return {"CANCELLED"}
        try:
            result = area_result(*self._picked())
        except GeoblenderError as exc:
            self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        except (ValueError, IndexError):
            self.report({"ERROR"}, tr("Choose two surfaces of the profile"))
            return {"CANCELLED"}
        self.report({"INFO"}, " · ".join(area_texts(result)))
        return {"FINISHED"}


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


def series_unavailable(_context: Any = None, _cmd: Any = None) -> str:
    """Por qué no se puede lanzar ahora «Serie de perfiles…», en el idioma de Geoblender, o "" (spec 028, T44; UI-13): sin proyecto, en
    solo lectura o con la versión activa no editable, lo de siempre; si no, sin una capa de líneas con alguna línea en el proyecto,
    «No hay capas de líneas en el proyecto: importe una en Topografía». Es su ``poll`` y la comprobación del menú
    (``commands.register_check``, que cuenta también con la versión, como ``bl.ui.provenance.version_check``). Si no se puede leer el
    proyecto, "" (lo dirá la orden al abrirse)."""
    from ...gis import store as gis_store  # al usarlo: habilitar no lo carga
    from . import core_provenance  # por el módulo: lo mismo que mira ``ProvenanceAwareOperator.poll``

    reason = core_provenance.write_unavailable() or core_provenance.version_unavailable(PROFILE_VERSION)
    if reason:
        return reason
    project = current_project()
    if project is None:
        return ""
    try:
        if gis_store.has_line_layer(project):
            return ""
    except (GeoblenderError, sqlite3.Error, OSError):
        LOGGER.debug("No se pudo mirar si hay capas de líneas para la serie", exc_info=True)
        return ""
    return tr("There are no layers of lines in the project: import one in Topography")


def draw_check(_context: Any, _cmd: Any) -> str:
    """La comprobación de «no aplicable ahora» de la herramienta de perfil: ninguna (spec 028, T11). La orden declara ``gis.profile_version``
    (de versión), pero dibujar no escribe: con la versión activa no editable el perfil interactivo sigue; lo que no se puede es guardarlo
    en ella, y eso lo dice «Guardar perfil» (UI-13). Sin ella, ``bl.ui.provenance`` le pondría «Versión no editable»."""
    return ""


def register() -> None:
    """Pone :func:`draw_check` a la herramienta de perfil y :func:`series_unavailable` a la serie si nadie les puso otra; idempotente."""
    from ..ui import commands

    if commands.check_of(DRAW_PROFILE) is None:
        commands.register_check(DRAW_PROFILE, draw_check)
    if commands.check_of(SERIES_COMMAND) is None:
        commands.register_check(SERIES_COMMAND, series_unavailable)


def unregister() -> None:
    """Al desactivar Geoblender: nada de la herramienta ni de un perfil abierto queda (principio 8), y se quitan :func:`draw_check` y
    :func:`series_unavailable`."""
    from ..ui import commands

    close_all()
    vars(_CHOICES).update(vars(_Choices()))  # sin listas retenidas del proyecto (principio 8)
    CHOSEN.clear()
    if commands.check_of(DRAW_PROFILE) is draw_check:
        commands.unregister_check(DRAW_PROFILE)
    if commands.check_of(SERIES_COMMAND) is series_unavailable:
        commands.unregister_check(SERIES_COMMAND)


classes: tuple[type, ...] = (GEOBLENDER_OT_gis_draw_profile, GEOBLENDER_OT_gis_save_profile, GEOBLENDER_OT_gis_open_profile,
                             GEOBLENDER_OT_gis_open_saved_profile, GEOBLENDER_OT_gis_create_profile_series, GEOBLENDER_OT_gis_export_profiles,
                             GEOBLENDER_OT_gis_profile_area)
"""T09: la herramienta; T11: guardar y abrir uno; T12: «Abrir perfil…», la serie y la exportación (las tres de Topografía ▸ Perfiles);
T40: el área entre dos superficies del perfil abierto."""

__all__ = ["AREA_COMMAND", "AreaResult", "CACHE", "CHOSEN", "DRAW_PROFILE", "GEOBLENDER_OT_gis_profile_area", "area_result",
           "area_surface_items", "area_texts", "area_unavailable", "open_area_dialog", "refresh_area_surfaces", "view_keys_text", "EXPORT_PROFILES", "FORMAT_ITEMS", "GEOBLENDER_OT_gis_create_profile_series",
           "GEOBLENDER_OT_gis_draw_profile", "GEOBLENDER_OT_gis_export_profiles", "GEOBLENDER_OT_gis_open_profile",
           "GEOBLENDER_OT_gis_open_saved_profile", "GEOBLENDER_OT_gis_save_profile", "GridCache", "LineLayer", "OPEN_PROFILE", "OPEN_SAVED_PROFILE",
           "SAVE_PROFILE", "TRACE", "axis_layer_items", "axis_line_items", "chosen_surfaces", "classes", "close_all", "current_project", "draw_check",
           "draw_surfaces", "elevation_area", "elevation_point", "EDGE_GAP_PX", "fit_elevation_area",
           "fill_surfaces", "free_name", "in_version", "line_layers", "offered_surfaces", "open_layout",
           "open_save_dialog", "paint_trace", "pick_tolerance_m", "plan_point", "prepare_surfaces", "refresh_axes", "refresh_saved", "register", "remember_surfaces",
           "restore_layout", "running_tool", "save_unavailable", "saved_items", "saved_status_text", "saved_text", "section_items", "series_unavailable", "status_text",
           "surface_detail", "unregister", "view_ray"]
