# SPDX-License-Identifier: GPL-3.0-or-later
"""El grosor de línea y el tamaño de punto de un objeto, tal como los guarda su aspecto (spec 019, T07b; RF-019-07).

Las superposiciones de ``bl/draw`` dibujan sobre el alambre de Blender (1 px, global), así que no tienen un grosor
propio por objeto: lo toman del espejo ``Object.geoblender.look`` (``line_width`` y ``point_size``) **solo si alguien
lo guardó** (``is_property_set``). Sin valor guardado, :func:`stored` da ``None`` y quien dibuja usa lo de siempre
(el predefinido de cada cargador): lo que se ve no cambia. Este módulo no importa ``gpu`` ni dibuja: son las
funciones puras (y medibles) que deciden qué valor se pasa al *shader*.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import bpy

from ..props.core import OBJECT_PROPERTY

__all__ = ["HALO_COLOR", "HALO_EXTRA_PX", "LINE_KINDS", "NATIVE_WIDTH", "PLAN_KINDS", "PLAN_WIDTH", "POINT_KINDS", "Stroke", "candidates", "index_factor", "invalidate", "note", "plan",
           "stored"]

LINE_KINDS = frozenset({"BREAKLINES", "CONTOURS", "BOUNDARY", "PROFILE", "CLIENT_INTENTION", "CONSTRAINT", "PHASE", "ADVANCE"})
"""Los tipos de objeto de aristas sueltas a los que se les dibuja el grosor de línea guardado."""
PLAN_KINDS = frozenset({"PHASE", "ADVANCE"})
"""Las fases y los avances (spec 022, T60; H3-4): aristas a la cota del GeoOrigin, **siempre con su trazo propio** (el alambre de Blender en la vista sólida es el negro del tema y no el color del objeto,
ilegible sobre el gris del fondo), con el color del objeto y **delante de lo demás** (están a la cota del GeoOrigin, por debajo del terreno): no hace falta que nadie guarde un grosor."""
PLAN_WIDTH = 2.5
"""El grosor de su trazo (px, por el tamaño de píxel) si nadie guardó otro: el predefinido del catálogo de aspecto (``core.appearance.catalog``: ``line_width``, 2,5 como el de las restricciones)."""
HALO_EXTRA_PX = 1.5
"""Lo que sobresale, a cada lado, el **borde oscuro** del trazo de una fase o un avance (px, por el tamaño de píxel; spec 022, T62, M-7): el color pastel de la paleta de los planes se pierde sobre el gris claro de
un MDT visto desde arriba y sobre el blanco; con un borde casi negro debajo se lee por su contorno sobre cualquier fondo (UI-25, UI-30)."""
HALO_COLOR = (0.0, 0.0, 0.0, 0.65)
"""El color (RGBA) de ese borde: negro con 65 % de opacidad, para no tapar del todo lo que hay debajo."""
POINT_KINDS = frozenset({"POINTS"})
"""Los tipos de objeto de vértices sueltos a los que se les dibuja el tamaño de punto guardado."""
NATIVE_WIDTH = 1.0
"""El grosor del alambre de Blender, en px: con un valor guardado de 1 o menos no se dibuja nada encima."""


_styled: dict[int, Any] = {}
_dirty = True
_count = -1


def note(obj: Any) -> None:
    """Anota que ``obj`` tiene un valor guardado (lo llama el ``update`` del espejo): así cada fotograma mira solo
    estos objetos y no recorre todos los de la escena."""
    _styled[obj.session_uid] = obj


def invalidate() -> None:
    """Pide rehacer la lista de objetos con valor guardado en el próximo dibujo (tras abrir un ``.blend`` o deshacer)."""
    global _dirty
    _dirty = True


def candidates() -> list[Any]:
    """Los objetos de Geoblender con un grosor o un tamaño guardado, y las fases y los avances (:data:`PLAN_KINDS`: siempre llevan trazo): el recorrido de todos los objetos solo se hace la primera vez, tras
    :func:`invalidate`, cuando **cambia cuántos objetos hay** (cargar o descargar datos del proyecto: T60) o cuando uno de los anotados ya no existe (se sustituyó: cargar otra vez); un objeto borrado
    se descarta."""
    global _dirty, _count
    count = len(bpy.data.objects)
    if _dirty or count != _count:
        _styled.clear()
        for obj in bpy.data.objects:
            if any(stored(obj, prop) is not None for prop in ("line_width", "point_size")) or kind_of(obj) in PLAN_KINDS:
                note(obj)
        _dirty = False
        _count = count
    alive: list[Any] = []
    gone = False
    for key, obj in list(_styled.items()):
        try:
            obj.name  # noqa: B018 - falla con ReferenceError si el objeto ya no existe
        except ReferenceError:
            del _styled[key]
            gone = True
        else:
            alive.append(obj)
    if gone:  # uno anotado ya no está: puede haber otros nuevos con el mismo recuento
        _dirty = True
        return candidates()
    return alive


@dataclass(frozen=True)
class Stroke:
    """Lo que se dibuja de un objeto: su ``primitive`` (``LINES`` o ``POINTS``) con ``size_px`` px (ya por el tamaño de
    píxel de la interfaz), si el color es el de su aspecto (``own_color``: el de ``Object.color``) o el del tema y si va
    **delante de lo demás** (``in_front``: sin prueba de profundidad; las fases y los avances, T60) y con qué ancho va su **borde oscuro** (``halo_px``: el ancho de la línea que se dibuja debajo, el del trazo más
    :data:`HALO_EXTRA_PX` a cada lado; 0: sin borde; las fases y los avances, T62)."""

    obj: Any
    primitive: str
    size_px: float
    own_color: bool
    in_front: bool = False
    halo_px: float = 0.0


def kind_of(obj: Any) -> str | None:
    """El tipo de Geoblender de ``obj`` (``Object.geoblender.kind``); ``None`` si no es de Geoblender."""
    return getattr(getattr(obj, OBJECT_PROPERTY, None), "kind", None)


def stored(obj: Any, prop: str) -> float | None:
    """El valor guardado de ``prop`` (``line_width`` o ``point_size``) en el aspecto de ``obj``; ``None`` si el objeto
    no es de Geoblender, no tiene aspecto o nadie lo cambió (se usa entonces lo de siempre)."""
    group = getattr(obj, OBJECT_PROPERTY, None)
    look = getattr(group, "look", None)
    if look is None or not look.is_property_set(prop):
        return None
    return float(getattr(look, prop))


def index_factor(obj: Any) -> float:
    """Por cuánto se multiplica el trazo de las curvas maestras de ``obj``: el ``line_width`` guardado (predefinido 1,
    que deja los 3 px de siempre) o 1 si no hay ninguno."""
    value = stored(obj, "line_width")
    return 1.0 if value is None else value


def plan(objects: Iterable[Any], *, pixel_size: float) -> list[Stroke]:
    """Qué se dibuja de ``objects`` por su aspecto: las aristas de los tipos de :data:`LINE_KINDS` con un grosor guardado
    mayor que el del alambre, y los vértices de los de :data:`POINT_KINDS` con un tamaño guardado. Sin valor guardado
    (o de 1 px o menos en las líneas), nada; **salvo las fases y los avances** (:data:`PLAN_KINDS`: T60, H3-4), que
    siempre llevan su trazo, con el grosor guardado o :data:`PLAN_WIDTH`, el color del objeto y delante de lo demás."""
    strokes: list[Stroke] = []
    for obj in objects:
        kind = kind_of(obj)
        if kind in PLAN_KINDS:
            width = stored(obj, "line_width")
            size = (PLAN_WIDTH if width is None else max(width, NATIVE_WIDTH)) * float(pixel_size)
            strokes.append(Stroke(obj, "LINES", size, True, True, size + 2.0 * HALO_EXTRA_PX * float(pixel_size)))
        elif kind in LINE_KINDS:
            width = stored(obj, "line_width")
            if width is not None and width > NATIVE_WIDTH:
                strokes.append(Stroke(obj, "LINES", width * float(pixel_size), obj.geoblender.look.is_property_set("color")))
        elif kind in POINT_KINDS:
            size = stored(obj, "point_size")
            if size is not None:
                strokes.append(Stroke(obj, "POINTS", size * float(pixel_size), obj.geoblender.look.is_property_set("color")))
    return strokes
