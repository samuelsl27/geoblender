# SPDX-License-Identifier: GPL-3.0-or-later
"""Interfaz: conmutador, barra superior, menús, accesos rápidos, iconos, atajos e
idioma (spec 003). Se registra el último (plan 001 §5.3, contrato 2; plan 003 DT15).

Orden de :func:`register` (CW §5; plan 003 §5.4, 1), con ``bl/props`` y ``bl/ops`` ya
registrados: iconos propios (``icons``: una colección de ``bpy.utils.previews``) → idioma (``i18n``: el catálogo de comandos en ``core.i18n`` y el idioma de las
preferencias; al desregistrar, el cambio de idioma pendiente) → clases propias de la interfaz (los menús y la pestaña «Proyecto» de la
spec 002, la lista de trabajos de la 004) → catálogo (``registry``: menús generados por ``menus``, provisionales y
textos) → sustitución de ``draw_left`` de la barra superior (``topbar``, con el añadido a
``TOPBAR_MT_editor_menus`` que lleva «Geoblender ▾» a la búsqueda F3) → fila de
acceso rápido de cada Vista 3D (``quick_access``: ``prepend`` a su fila 2) → menú del tipo
activo (``headers``: ``append`` a la fila 1 y al clic derecho de la Vista 3D y del
Outliner) → barra de estado minera (``statusbar``: un ``append`` a la barra de estado, sus
campos y la suscripción de ``msgbus`` al cursor 3D, renovada en ``load_post``) → campo
«jobs» de la barra de estado (``jobs``, spec 004: los trabajos en segundo plano, en los dos
modos) → la procedencia (``provenance``, spec 008: sus campos de la barra de estado, el
número del control 7 y la escucha del proyecto, con su temporizador) → la versión activa
(``version_panels``, spec 009: el texto del control 8, la escucha de los indicadores y las
comprobaciones de sus órdenes; redibujar las barras lo pide ``bars``, T35 y T41) → los
materiales de la cubicación (``res_panels``, spec 011: la escucha de los indicadores; la ventana de
los límites, ``constraint_panels``, spec 012, solo trae clases) → vistas
(``views``: el manejador ``load_post`` que olvida su estado de sesión) → Elemento activo
(``view_panels``, spec 010: la suscripción de ``msgbus`` al objeto activo, renovada en
``load_post``, y las escuchas del proyecto y de sus indicadores) → disposiciones
(``layouts``: las comprobaciones de Quitar y Restaurar y su manejador ``load_post``; al
desregistrar, el temporizador de lo pendiente) → proveedores de
la Leyenda y del Filtro de datos (``context``: al desregistrar, se olvidan) → línea de
comandos (``command_line``: al desregistrar, olvida su última lista) → ayuda (``help``:
al desregistrar, olvida la última página escrita) → conmutador
(``switcher``: su manejador ``load_post``; al desregistrar, devuelve cada ventana en modo
Geoblender a su espacio de Blender y retira su temporizador) → filtro de paneles nativos
(``native_filter``, spec 019: se pone mientras alguna ventana esté en modo Geoblender; al
desregistrar, se retira y se devuelve cada ``poll``) → atajos del catálogo en el
*keyconfig* de complementos (``keymap``). Cada paso
anota cómo deshacerse en una pila, y :func:`unregister` la recorre al revés: deshace solo
lo hecho, también si el registro falló a medias. Las dos son idempotentes.
"""

from __future__ import annotations

from collections.abc import Callable

from ..registry import register_classes, unregister_classes
from . import (
    command_line,
    commands,
    constraint_panels,
    context,
    core_menus,
    core_panel,
    des_panels,
    dh_panels,
    dump_panels,
    element_panel,
    headers,
    i18n,
    icons,
    jobs,
    keymap,
    layouts,
    menus,
    native_filter,
    notices,
    pit_panels,
    plan_card,
    plan_findings,
    plan_panels,
    profile_card,
    provenance,
    quick_access,
    registry,
    res_panels,
    statusbar,
    switcher,
    topbar,
    version_panels,
    view_panels,
    views,
)
from . import help as help_pages

# Clases de los módulos de este subpaquete, en orden de registro (plan 001 §5.3,
# contrato 2): los menús y la pestaña «Proyecto» de core (spec 002) con los paneles de la
# vista regenerable que van en ella (spec 010: Elemento activo), los paneles reales de
# la interfaz (spec 003), la lista de trabajos (spec 004), lo obsoleto (spec 008), la ventana y
# el menú de la versión activa (spec 009), la pestaña «Sondeos» (spec 005), la ventana de los
# materiales de la cubicación y N ▸ Proyecto ▸ Cubicaciones, que es también su ventana (spec 011),
# las ventanas de los límites y las restricciones y la pestaña «Restricción» (spec 012), y las
# ventanas del diseño de explotación (spec 013: Perfiles de banco…).
classes: tuple[type, ...] = (
    *core_menus.classes,
    *core_panel.classes,
    *view_panels.classes,
    *element_panel.classes,
    *headers.classes,
    *quick_access.classes,
    *context.classes,
    *layouts.classes,
    *jobs.classes,
    *provenance.classes,
    *version_panels.classes,
    *dh_panels.classes,
    *res_panels.classes,
    *constraint_panels.classes,
    *des_panels.classes,
    *pit_panels.classes,
    *plan_panels.classes,
    *dump_panels.classes,
)

_UNDO: list[Callable[[], None]] = []


def _register_classes() -> None:
    core_panel.localize()
    view_panels.localize()
    element_panel.localize()
    dh_panels.localize()
    res_panels.localize()
    constraint_panels.localize()
    des_panels.localize()
    plan_panels.localize()
    dump_panels.localize()
    register_classes(classes)


def _register_catalog() -> None:
    registry.register(menus.build())


def _install_topbar() -> None:
    topbar.install()


def register() -> None:
    """Registra la interfaz en el orden de CW §5; si ya lo está, no hace nada. Si algo
    falla, deshace lo hecho antes de propagar el error."""
    if _UNDO:
        return
    steps: tuple[tuple[Callable[[], object], Callable[[], None]], ...] = (
        (icons.register, icons.unregister),
        (i18n.install, i18n.cancel),
        (_register_classes, lambda: unregister_classes(classes)),
        (_register_catalog, registry.unregister),
        (_install_topbar, topbar.restore),
        (quick_access.install, quick_access.uninstall),
        (headers.install, headers.uninstall),
        (statusbar.install, statusbar.uninstall),
        (jobs.install, jobs.uninstall),
        (provenance.install, provenance.uninstall),
        (notices.install, notices.uninstall),
        (version_panels.install, version_panels.uninstall),
        (res_panels.install, res_panels.uninstall),
        (views.register, views.unregister),
        (view_panels.register, view_panels.unregister),
        (constraint_panels.install, constraint_panels.uninstall),
        (des_panels.install, des_panels.uninstall),
        (pit_panels.install, pit_panels.uninstall),
        (plan_card.install, plan_card.uninstall),
        (profile_card.install, profile_card.uninstall),
        (plan_panels.install, plan_panels.uninstall),
        (dump_panels.install, dump_panels.uninstall),
        (plan_findings.install, plan_findings.uninstall),
        (layouts.register, layouts.unregister),
        (lambda: None, context.clear),
        (lambda: None, command_line.clear),
        (lambda: None, help_pages.clear),
        (switcher.register, switcher.unregister),
        (native_filter.register, native_filter.unregister),
        (keymap.register, keymap.unregister),
    )
    try:
        for do, undo in steps:
            do()
            _UNDO.append(undo)
    except BaseException:
        unregister()
        raise


def repair() -> str:
    """Ayuda ▸ Reparar la interfaz (RF-003-24; CW §5): vuelve a cargar los iconos (con el
    tamaño de la escala de ahora), vuelve a sustituir ``draw_left`` si ya no es el de
    Geoblender (lo pisó otro complemento o una recarga; nunca envuelve dos veces), vuelve a
    poner los añadidos (también el de F3) y los atajos del catálogo, recalcula la
    disponibilidad y pone otra vez los textos de las clases del catálogo
    (``registry.relabel``: un menú o un panel que pasa a estar disponible pierde su
    «Disponible en …», y al revés; spec 003, T45).
    Idempotente. Devuelve el modo de la barra (``patched`` o ``compat``)."""
    if not _UNDO:
        return ""
    icons.reload()
    mode = topbar.install()
    quick_access.install()
    headers.install()
    statusbar.install()
    jobs.install()
    provenance.install()
    notices.install()
    version_panels.install()
    native_filter.rescan()
    keymap.unregister()
    keymap.register()
    commands.refresh()
    registry.relabel()
    return mode


def unregister() -> None:
    """Deshace en orden inverso lo que hizo :func:`register`; sin registro previo, no
    hace nada. Si un paso falla, sigue con los demás y propaga el primer error."""
    first_error: BaseException | None = None
    while _UNDO:
        undo = _UNDO.pop()
        try:
            undo()
        except BaseException as exc:  # se sigue deshaciendo el resto
            if first_error is None:
                first_error = exc
    if first_error is not None:
        raise first_error
