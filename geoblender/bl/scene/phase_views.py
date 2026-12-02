# SPDX-License-Identifier: GPL-3.0-or-later
"""Las fases de una partición y los contornos de los avances en la vista (spec 022, T37; HU-022-5; RF-022-30; plan 022 §5.5; ADR-0005, ADR-0032, ADR-0033, ADR-0034).

:func:`register` registra en ``bl.scene.views`` los cargadores de la capa de fases de una partición (``res_phs_<código>``, :func:`load_phases`; tipo :data:`PHASE_KIND`, ``PHASE``) y de la capa de
contornos de un plan de avances (``res_pad_<plan>``, :func:`load_contours`; tipo :data:`ADVANCE_KIND`, ``ADVANCE``) y :func:`unregister` los quita (desactivar Geoblender no deja ninguno). Lo que hace la
vista con lo cargado (la colección de su versión, ``Object.geoblender``, su nombre generado, el recorte y el aspecto guardado, ADR-0033) es de ``views``, como con los demás datos.

**Qué se dibuja.** **Un objeto por fase** y **uno por contorno de avance** (un frente en un periodo), **en alambre** y delante de lo demás, con los anillos que guarda la capa (los de una fase, con sus
huecos; los de un contorno, cerrados) a la cota Z del GeoOrigin (una fase no tiene cota: es un polígono en planta). Los vértices absolutos (float64) pasan a **locales** con ``bl.scene.mesh`` (ADR-0005;
la ida y vuelta a ±8 km del origen no pierde más de 0,5 mm) y el objeto queda con la matriz identidad. **Color y rótulo, nunca solo color** (UI-31): el color es el de su orden en la paleta de los planes
(:data:`PALETTE`: una fase por su orden; un periodo por el de sus fechas) y el nombre del objeto va a la vista (``show_name``). Cada objeto lleva en una propiedad de ID qué
es (:data:`PHASE_PROPERTY` con el nombre de la fase; :data:`FRONT_PROPERTY` y :data:`PERIOD_PROPERTY` con el código del frente y del periodo), que lee la ficha (``bl.ui.plan_card``).

**El rótulo** (T60; H3-4): Blender escribe el nombre de un objeto en su origen y todos están en el origen de la escena (matriz identidad), así que **no se usa ``show_name``**: cada objeto lleva en propiedades de ID
el texto del rótulo (:data:`LABEL_PROPERTY`: el nombre de la fase; el periodo y el frente de un avance) y **un punto de dentro de su geometría** (:data:`LABEL_AT_PROPERTY`, en locales,
``reserves.plan_labels.interior_point``) y la superposición ``bl.draw.scene_labels`` lo escribe allí. El color lo dibuja ``bl.draw.look`` (``style.PLAN_KINDS``): el alambre de Blender es el negro del tema.

**El MDT y la excavación de cada avance** (T60; H3-5): ``res_mdt_<plan>_<periodo>`` y ``res_exc_<plan>_<periodo>`` son superficies (rejillas del proyecto, la excavación con ``NaN`` fuera de su ventana) y se cargan
**como cualquier superficie del diseño** (``des_views.load_design_grid``, tipo ``DESIGN``), por periodo, con el nombre que dio la persona (:func:`own_title`). Como las fases y los avances, **encuadran la vista** al
cargarlos (``views.framing_names``).

**Se regenera de la base**: un ``.blend`` es una vista, no la fuente de verdad; borrar los objetos y cargar de nuevo los deja igual, y lo que una persona guardó del aspecto vuelve al cargar
(``views._restore_look``). **Solo lee**: cargar no escribe nada ni cambia ninguna operación. Se carga **en pasos**: cerrados antes de terminar, no dejan nada.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Generator, Sequence
from typing import Any

import bpy
import numpy as np

from ...core.georef import world_to_local
from ...reserves import provenance as declared
from . import des_views, views
from .gis_views import _polylines
from .mesh import mesh_from_arrays, mesh_vertices_local

__all__ = ["ADVANCE_KIND", "ADVANCE_LABEL", "ADVANCE_PREFIX", "FRONT_PROPERTY", "LABEL_AT_PROPERTY", "LABEL_PROPERTY", "PALETTE", "PERIOD_PROPERTY", "PHASE_KIND", "PHASE_LABEL", "PHASE_PREFIX",
           "PHASE_PROPERTY", "SURFACES", "color_of", "load_contours", "load_phases", "own_title", "register", "unregister"]

PHASE_KIND = "PHASE"
"""El tipo (``Object.geoblender.kind``) del objeto de una fase."""
PHASE_LABEL = "Partition"
"""El ``msgid`` del tipo en el nombre generado de sus objetos («Partición Fases de la cantera · V01 [VIGENTE] · A»). El dato es **la partición** y cada objeto, una fase de ella: el tipo «Fase» repetía el nombre
(«Fase Fases 1»; T62, M-1)."""
PHASE_PREFIX = declared.FAMILIES_BY_CODE[declared.PHASE_LAYER].prefix
"""El comienzo del nombre del dato que carga (``res_phs_``: la capa de fases de una partición)."""
ADVANCE_KIND = "ADVANCE"
"""El tipo del objeto del contorno de un avance."""
ADVANCE_LABEL = "Advance"
"""El ``msgid`` del tipo en el nombre generado de sus objetos."""
ADVANCE_PREFIX = declared.FAMILIES_BY_CODE[declared.ADVANCE_CONTOURS].prefix
"""El comienzo del nombre del dato que carga (``res_pad_``: la capa de contornos de un plan)."""
PHASE_PROPERTY = "geoblender_phase"
"""La propiedad de ID del objeto de una fase con su nombre."""
FRONT_PROPERTY = "geoblender_front"
"""La propiedad de ID del objeto de un avance con el código de su frente."""
PERIOD_PROPERTY = "geoblender_period"
"""La propiedad de ID del objeto de un avance con el código de su periodo."""
LABEL_PROPERTY = "geoblender_label"
"""La propiedad de ID con el texto del rótulo de la vista (T60): el nombre de la fase; el periodo y el frente de un avance."""
LABEL_AT_PROPERTY = "geoblender_label_at"
"""La propiedad de ID con el sitio del rótulo: un punto de dentro de la geometría del objeto, en **locales** respecto al GeoOrigin (``x, y, z``; nunca absolutas en float32)."""
SURFACES: tuple[tuple[str, str], ...] = ((declared.ADVANCE_SURFACE, "Surface"), (declared.ADVANCE_EXCAVATION, "Surface"))
"""Las familias de datos del plan que son una superficie por periodo —el MDT y la excavación de cada avance— con el ``msgid`` de su tipo en el nombre generado (T60; H3-5)."""
PALETTE: tuple[str, ...] = ("#8CD3FF", "#FFB48F", "#8FE3C4", "#F2A6E4", "#FFCF70", "#B9B9FF", "#C6E36B", "#7FE5E0")
"""Los colores por orden de las fases y los periodos (``#RRGGBB``): la copia de ``core.appearance.catalog.PLAN_PALETTE`` (``bl`` no importa el catálogo al habilitar, RNF-001-03; una prueba las compara)."""


def color_of(position: int) -> tuple[float, float, float, float]:
    """El color (RGBA, 0 a 1) del elemento que ocupa la posición ``position`` (desde 0) de su lista: el de :data:`PALETTE`; con más elementos que colores, vuelve al primero."""
    text = PALETTE[position % len(PALETTE)]
    return (int(text[1:3], 16) / 255.0, int(text[3:5], 16) / 255.0, int(text[5:7], 16) / 255.0, 1.0)


def _wire(rings: Sequence[np.ndarray], name: str, request: views.ViewRequest) -> bpy.types.Object:
    """Un objeto con los ``rings`` (cerrados, ``(n, 2)`` absolutos float64) como aristas a la cota Z del GeoOrigin, en locales y con matriz identidad."""
    height = float(request.origin.z0)
    drawn = [np.column_stack([np.asarray(ring, dtype=np.float64)[:, :2], np.full(len(ring), height, dtype=np.float64)]) for ring in rings]
    vertices, edges, _owners = _polylines(drawn)
    mesh = mesh_from_arrays(name, vertices, edges=edges, origin=request.origin)
    try:
        obj = bpy.data.objects.new(name, mesh)
    except BaseException:
        bpy.data.meshes.remove(mesh)
        raise
    return obj


def _show(obj: bpy.types.Object, position: int) -> None:
    """Lo que la vista de un contorno lleva siempre: alambre delante de lo demás y el color de su orden (el trazo, de ``bl.draw.look``); **el nombre no** (``show_name`` lo apilaría en el origen de la
    escena: lo escribe ``bl.draw.scene_labels``, :func:`_note_label`; color y rótulo, UI-31)."""
    obj.color = color_of(position)
    obj.display_type = "WIRE"
    obj.show_in_front = True
    obj.show_name = False


def _note_label(obj: bpy.types.Object, rings: Sequence[np.ndarray], text: str, request: views.ViewRequest) -> None:
    """Anota en ``obj`` su rótulo (``text``) y **un punto de dentro de lo que cercan** ``rings`` (absolutos float64) en locales (:data:`LABEL_AT_PROPERTY`); un anillo sin superficie rotula en su primer
    vértice. No toca el proyecto."""
    from ...reserves.plan_labels import interior_point  # al cargar: no al habilitar

    try:
        x, y = interior_point(rings)
    except ValueError:  # sin superficie: un vértice de lo que hay
        x, y = (float(value) for value in np.asarray(rings[0], dtype=np.float64)[0, :2])
    origin = request.origin
    at = world_to_local(np.array([[x, y, float(origin.z0)]], dtype=np.float64), origin)[0]
    obj[LABEL_PROPERTY] = text
    obj[LABEL_AT_PROPERTY] = [float(at[0]), float(at[1]), float(at[2])]


def _parts(objects: Sequence[bpy.types.Object], notes: Sequence[str]) -> views.ViewParts:
    found = [mesh_vertices_local(obj.data) for obj in objects if len(obj.data.vertices)]
    bounds = (np.min([item.min(axis=0) for item in found], axis=0), np.max([item.max(axis=0) for item in found], axis=0)) if found else None
    return views.ViewParts(tuple(objects), bounds, tuple(notes))


def _discard(objects: Sequence[bpy.types.Object]) -> None:
    for obj in objects:
        mesh = obj.data
        bpy.data.objects.remove(obj)
        bpy.data.meshes.remove(mesh)


def load_phases(request: views.ViewRequest) -> Generator[float, None, views.ViewParts]:
    """Los pasos que cargan la capa de fases ``request.record`` (``res_phs_``): un objeto por fase, en su orden, con sus anillos (el exterior y sus huecos, de todas sus partes) en alambre, en locales y
    con el color de su orden (véase el módulo). Una capa sin fases da ninguna y lo dice. Si se cierran o fallan a medias, borra lo que creó. Solo lee."""
    from ...core.i18n import tr  # al cargar: no al habilitar
    from ...reserves.phases_layer import read_phase_layer  # al cargar: trae la geometría de las fases (RNF-001-03)

    with request.project.read() as conn:
        rows = read_phase_layer(conn, request.record.locator)
        label = _label(request, conn)
    yield 0.05
    objects: list[bpy.types.Object] = []
    notes: list[str] = []
    try:
        for position, row in enumerate(rows):
            rings = [ring for part in row.polygons for ring in part]
            obj = _wire(rings, f"{request.name} · {row.name}", request)
            objects.append(obj)
            obj[PHASE_PROPERTY] = row.name
            _show(obj, position)
            _note_label(obj, rings, row.name, request)
            yield 0.05 + 0.9 * (position + 1) / len(rows)
        if not rows:
            notes.append(tr("The partition «{name}» has no phases: there is nothing to draw", name=label))
        return _parts(objects, notes)
    except BaseException:  # cerrados antes de terminar (Esc): no queda ni el objeto ni su malla
        _discard(objects)
        raise


def load_contours(request: views.ViewRequest) -> Generator[float, None, views.ViewParts]:
    """Los pasos que cargan la capa de contornos ``request.record`` (``res_pad_``): un objeto por contorno (un frente en un periodo) con sus anillos en alambre, en locales, con el color de su periodo
    (por el orden de sus fechas) y el código de su frente y de su periodo en sus propiedades (véase el módulo). Si se cierran o fallan a medias, borra lo que creó. Solo lee."""
    from ...core.i18n import tr  # al cargar: no al habilitar
    from ...reserves.advance_layer import read_contour_layer  # al cargar: trae las capas de los avances (RNF-001-03)

    with request.project.read() as conn:
        rows = read_contour_layer(conn, request.record.locator)
        label = _label(request, conn)
    yield 0.05
    order = {code: number for number, code in enumerate(dict.fromkeys(item.period for item in sorted(rows, key=lambda row: (row.end_date, row.period))))}
    objects: list[bpy.types.Object] = []
    notes: list[str] = []
    try:
        for position, row in enumerate(rows):
            obj = _wire([ring for ring in row.lines], f"{request.name} · {row.period_name or row.period} · {row.front_name or row.front}", request)
            objects.append(obj)
            obj[FRONT_PROPERTY] = row.front
            obj[PERIOD_PROPERTY] = row.period
            _show(obj, order[row.period])
            _note_label(obj, [ring for ring in row.lines], f"{row.period_name or row.period} · {row.front_name or row.front}", request)
            yield 0.05 + 0.9 * (position + 1) / len(rows)
        if not rows:
            notes.append(tr("The plan «{name}» has no advance contours: there is nothing to draw", name=label))
        return _parts(objects, notes)
    except BaseException:
        _discard(objects)
        raise


def own_title(project: Any, conn: sqlite3.Connection, version_uid: str, name: str) -> str:
    """El nombre propio de lo que carga cada cargador (:data:`~bl.scene.views.OwnTitleReader`; spec 022, T57; H3-1; UI-08): la partición, con el nombre que le dio la persona, y el plan de avances, con el
    suyo —«Partición Fases de la ampliación · V01 [VIGENTE] · A»—, nunca el nombre estable del dato (``res_phs_phs_001``) ni su código. Lo lee ``reserves.plan_names``, cargado al usarlo. Solo lee."""
    from ...reserves import plan_names  # al usarlo: registrar no lo carga

    return plan_names.title(project, conn, version_uid, name)


def _label(request: views.ViewRequest, conn: sqlite3.Connection) -> str:
    """Cómo se llama lo que carga ``request`` en los avisos: su nombre propio (:func:`own_title`) o, sin él, su nombre legible (nunca el nombre estable del dato)."""
    from ...core.versions import read as versions_read  # al cargar: no al habilitar
    from ...core.views import card

    uid = request.record.uid
    owner = versions_read.dataset_versions(conn, [uid]).get(uid, "") if versions_read.has_versions(conn) else ""
    return own_title(request.project, conn, owner, request.record.name) or card.readable_name(request.record.name)


def register() -> None:
    """Registra los cargadores de la capa de fases y de la de contornos de los avances si aún no tienen uno; idempotente."""
    current = views.loaders()
    if PHASE_PREFIX not in current:
        views.register_loader(PHASE_PREFIX, PHASE_KIND, PHASE_LABEL, load_phases, own_title=own_title, frame=True)
    if ADVANCE_PREFIX not in current:
        views.register_loader(ADVANCE_PREFIX, ADVANCE_KIND, ADVANCE_LABEL, load_contours, own_title=own_title, frame=True)
    for family, label in SURFACES:
        prefix = declared.FAMILIES_BY_CODE[family].prefix
        if prefix not in current:  # el MDT y la excavación de cada avance, como cualquier superficie del diseño (H3-5)
            views.register_loader(prefix, des_views.KIND, label, des_views.load_design_grid, own_title=own_title, frame=True)


def unregister() -> None:
    """Quita los cargadores de fases y de contornos (el de otro con el mismo comienzo, no); idempotente."""
    wanted = [(declared.FAMILIES_BY_CODE[family].prefix, des_views.load_design_grid) for family, _label in reversed(SURFACES)]
    for prefix, load in (*wanted, (ADVANCE_PREFIX, load_contours), (PHASE_PREFIX, load_phases)):
        found = views.loaders().get(prefix)
        if found is not None and found.load is load:
            views.unregister_loader(prefix)
