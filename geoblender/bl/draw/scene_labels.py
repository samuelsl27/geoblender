# SPDX-License-Identifier: GPL-3.0-or-later
"""Los rótulos de las fases y los avances de la escena, en la Vista 3D (spec 022, T60; H3-4; RF-022-30; UI-28, UI-30, UI-31).

Blender escribe el nombre de un objeto (``show_name``) en el **origen del objeto**, y los objetos ``PHASE`` y ``ADVANCE`` están todos en el origen de la escena (matriz identidad: nunca el origen del
GeoOrigin en ``Object.location``, ADR-0005): salían todos los nombres en el mismo sitio, unos sobre otros. Esta superposición (``SpaceView3D.draw_handler_add``, ``POST_PIXEL``, como
``bl.draw.dh_overlay``) escribe en su lugar el rótulo de cada uno: el texto que anotó el cargador (``phase_views.LABEL_PROPERTY``: el nombre de la fase; el periodo y el frente de un avance) en **un punto
de dentro de su geometría** (``phase_views.LABEL_AT_PROPERTY``, en locales: ``reserves.plan_labels.interior_point``), de los objetos visibles de la vista y con las superposiciones encendidas.

**Se lee sobre cualquier fondo** (UI-30): el texto es **blanco sobre un fondo oscuro con** :data:`BACKDROP` **de opacidad** (4,5:1 o más sobre el fondo de la vista del tema oscuro, del claro y del blanco: lo
comprueba ``tests/blender/test_plan_views.py``), y **el color del objeto** va en un cuadro junto al texto (UI-31: el color nunca es la única señal, y el texto no depende de él). **Los que caerían uno
sobre otro no se solapan** (``design.label_layout.spread_labels``, T62, M-6: el que estorba se **desplaza** unas alturas de texto hasta un sitio libre; solo si no cabe en ninguno se salta, y sigue en el Outliner y
en su ficha). Un error al dibujar se registra una vez y la superposición se apaga hasta
volver a registrar. No guarda nada: lo dibujado sale de lo que lleva cada objeto.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import blf
import bpy
import numpy as np
from mathutils import Vector

from ...design.label_layout import spread_labels
from . import dh_overlay, style
from .dh_overlay import Box, Text

__all__ = ["BACKDROP", "MAX_LABELS", "SceneLabel", "TEXT_COLOR", "drawing", "label_items", "register", "shown_labels", "unregister"]

LOGGER = logging.getLogger("geoblender.bl.draw")

BACKDROP = (0.0, 0.0, 0.0, 0.70)
"""El fondo oscuro del rótulo (RGBA): con el texto blanco encima da más de 4,5:1 sobre el fondo de la vista de los dos temas de Blender y sobre el blanco (UI-30)."""
TEXT_COLOR = (1.0, 1.0, 1.0, 1.0)
"""El texto del rótulo: blanco."""
MAX_LABELS = 200
"""Cuántos rótulos se dibujan como mucho en una región (los más cercanos al centro): una partición de 20 fases y un plan de 8 periodos × 2 frentes caben de sobra."""
SWATCH_PX = 10.0
GAP_PX = 5.0
PAD_PX = 3.0
CULL_PX = 64.0

_handle: Any = None
_failed = False


@dataclass(frozen=True)
class SceneLabel:
    """El rótulo de un objeto: su ``text``, su sitio ``xyz`` (local, el del objeto con matriz identidad) y el ``color`` RGBA de su objeto."""

    text: str
    xyz: tuple[float, float, float]
    color: tuple[float, float, float, float]


def drawing() -> bool:
    """Si la superposición está registrada (dibuja en cada Vista 3D)."""
    return _handle is not None


def label_items(labels: Sequence[SceneLabel], matrix: Any, size: tuple[float, float], scale: float, measure: Callable[[str], float]) -> list[Any]:
    """Lo que se dibuja en píxeles de la región (``size``) para ``labels`` con la matriz de la vista ``matrix`` (la de proyección por la de vista, 4 × 4): por cada rótulo que cae en la región y no
    se solapa con otro ya puesto (``spread_labels``: el que estorba baja o sube unas alturas de texto), su fondo, su cuadro de color y su texto (``dh_overlay.Box`` y ``Text``), centrado en el punto del objeto. Como mucho :data:`MAX_LABELS`, los más
    cercanos al centro. ``measure`` da el ancho en px de un texto; ``scale``, la escala de la interfaz."""
    if not labels:
        return []
    shown = dh_overlay.to_screen([label.xyz for label in labels], matrix, size)
    inside = (np.isfinite(shown[:, 0]) & np.isfinite(shown[:, 1]) & (shown[:, 0] >= -CULL_PX) & (shown[:, 0] <= size[0] + CULL_PX) & (shown[:, 1] >= -CULL_PX) & (shown[:, 1] <= size[1] + CULL_PX))
    index = np.flatnonzero(inside)
    if len(index) > MAX_LABELS:
        centre = np.array(size, dtype=np.float64) / 2.0
        order = np.argsort(np.hypot(shown[index, 0] - centre[0], shown[index, 1] - centre[1]), kind="stable")
        index = np.sort(index[order[:MAX_LABELS]])
    swatch, gap, pad, height = SWATCH_PX * scale, GAP_PX * scale, PAD_PX * scale, dh_overlay.FONT_PX * scale
    wides = [float(measure(labels[i].text)) + swatch + gap for i in index.tolist()]
    lefts = [float(shown[i, 0]) - wide / 2.0 for i, wide in zip(index.tolist(), wides, strict=True)]
    lows = [float(shown[i, 1]) - height / 2.0 for i in index.tolist()]
    placed = spread_labels(list(zip(lefts, lows, strict=True)), wides, height + 2.0 * pad)  # el que caería sobre otro se desplaza hasta un sitio libre (T62, M-6)
    items: list[Any] = []
    for position, left, low in placed:
        label, wide = labels[int(index[position])], wides[position]
        items.append(Box(left - pad, low - pad, left + wide + pad, low + height + pad, BACKDROP))
        items.append(Box(left, low + (height - swatch) / 2.0, left + swatch, low + (height + swatch) / 2.0, tuple(float(c) for c in label.color[:3]) + (1.0,)))  # type: ignore[arg-type]
        items.append(Text(left + swatch + gap, low + 2.0 * scale, label.text, TEXT_COLOR))
    return items


def shown_labels(context: Any, space: Any) -> list[SceneLabel]:
    """Los rótulos de las fases y los avances visibles en la Vista 3D ``space`` (``style.PLAN_KINDS``): su texto y su sitio, que anotó el cargador, y el color de su objeto. Solo lee."""
    from ..scene import phase_views  # al dibujar: el cargador de las fases y los avances

    view_layer = context.view_layer
    found: list[SceneLabel] = []
    for obj in style.candidates():
        text, at = obj.get(phase_views.LABEL_PROPERTY), obj.get(phase_views.LABEL_AT_PROPERTY)
        if style.kind_of(obj) not in style.PLAN_KINDS or not text or at is None or obj.mode == "EDIT" or not obj.visible_get(view_layer=view_layer, viewport=space):
            continue
        place = obj.matrix_world @ Vector(tuple(float(c) for c in at))
        found.append(SceneLabel(str(text), (float(place.x), float(place.y), float(place.z)), tuple(float(c) for c in obj.color)))  # type: ignore[arg-type]
    return found


def _measure(text: str) -> float:
    return float(blf.dimensions(dh_overlay.FONT_ID, text)[0])


def _draw() -> None:
    """El manejador ``POST_PIXEL`` de cada Vista 3D (véase el módulo)."""
    global _failed
    if _failed:
        return
    try:
        context = bpy.context
        space, region, rv3d = context.space_data, context.region, context.region_data
        if space is None or region is None or rv3d is None or not space.overlay.show_overlays:
            return
        labels = shown_labels(context, space)
        if not labels:
            return
        scale = float(context.preferences.system.ui_scale)
        size = (float(region.width), float(region.height))
        blf.size(dh_overlay.FONT_ID, dh_overlay.FONT_PX * scale)
        items = label_items(labels, np.array(rv3d.perspective_matrix), size, scale, _measure)
        if items:
            dh_overlay.paint(items, size, scale=scale)
    except Exception:  # una traza por fotograma no ayuda a nadie
        _failed = True
        LOGGER.exception("No se pueden dibujar los rótulos de las fases y los avances: la superposición se apaga")


def register() -> None:
    """Pone el manejador de dibujo; si ya está, nada."""
    global _handle, _failed
    if _handle is None:
        _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL")
    _failed = False


def unregister() -> None:
    """Quita el manejador de dibujo; si no está, nada."""
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, "WINDOW")
        _handle = None
