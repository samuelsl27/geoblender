# SPDX-License-Identifier: GPL-3.0-or-later
"""Dibujo en la vista 3D con ``gpu``: superposiciones y elementos temporales.

- ``contours``: las curvas maestras con trazo grueso sobre el alambre de Blender (spec 006,
  T55), con su manejador de dibujo y el de actualización, que :func:`register` pone y
  :func:`unregister` quita.
- ``look``: el grosor de línea y el tamaño de punto guardados en el aspecto de un objeto (spec 019, T07b): solo
  dibuja los objetos que los tienen guardados (``style`` decide qué; sin valor guardado, nada), con su manejador de
  dibujo y el de actualización.
- ``scene_labels``: los rótulos de las fases y los avances de la escena, en un punto de dentro de cada uno (spec 022, T60; H3-4), con su manejador de dibujo.
- ``dh_overlay``: las etiquetas, las leyendas y las marcas de las bocas de los sondeos (spec
  005, T30), con su manejador de dibujo.
- ``constraints``: «Ver restricciones y límites» (spec 012, T26): la superposición del control 30,
  que solo tiene sus manejadores de dibujo mientras está activa. No se importa al registrar
  (nada pesado en ``register()``): lo importa la orden que la activa; :func:`unregister` la quita
  si está importada y activa (principio 8).
- ``design``: la vista previa de semillas, dominios y restricciones (spec 013, T25): igual que la
  anterior, solo existe mientras está activa, la importa su orden (o su propiedad) y
  :func:`unregister` la quita.
- ``entity``: la vista previa de una entidad de diseño (spec 015, T29): como la anterior, solo existe
  mientras está activa, la importa su orden y :func:`unregister` la quita.
- ``plan``: la vista previa del plan, de las fases y de los avances (spec 022, T38): como la anterior, solo existe
  mientras está activa, la importa su orden y :func:`unregister` la quita.
- ``dump``: la vista previa de los destinos del estéril y del balance de tierras (spec 031, T27): como la anterior, solo
  existe mientras está activa, la importa su orden y :func:`unregister` la quita.
- ``profile``: el alzado 2D de un perfil de superficies en su área (spec 028, T08): como la anterior, solo existe mientras se
  ve, la importa su orden y :func:`unregister` la quita.
"""

from __future__ import annotations

import sys

from ..registry import register_classes, unregister_classes
from . import contours, dh_overlay, look, scene_labels

# Clases de los módulos de este subpaquete, en orden de registro (plan 001 §5.3,
# contrato 2); vacía hasta que una spec añada la primera.
classes: tuple[type, ...] = ()
_OVERLAYS = (contours, dh_overlay, look, scene_labels)
CONSTRAINTS_MODULE = f"{__name__}.constraints"
"""El módulo de la superposición de las restricciones (se importa al activarla)."""
DESIGN_MODULE = f"{__name__}.design"
"""El módulo de la vista previa de semillas, dominios y restricciones (se importa al activarla)."""
ENTITY_MODULE = f"{__name__}.entity"
"""El módulo de la vista previa de una entidad de diseño (se importa al activarla)."""
PLAN_MODULE = f"{__name__}.plan"
"""El módulo de la vista previa del plan, de las fases y de los avances (se importa al activarla)."""
DUMP_MODULE = f"{__name__}.dump"
"""El módulo de la vista previa de los destinos del estéril y del balance de tierras (se importa al activarla)."""
PROFILE_MODULE = f"{__name__}.profile"
"""El módulo del alzado de un perfil de superficies (se importa al abrirlo)."""


def register() -> None:
    """Registra ``classes`` y las superposiciones (las curvas maestras y los sondeos); si ya lo
    están, no hace nada. Si algo falla, deshace lo hecho antes de propagar el error."""
    register_classes(classes)
    try:
        for overlay in _OVERLAYS:
            overlay.register()
    except BaseException:
        for overlay in reversed(_OVERLAYS):
            overlay.unregister()
        unregister_classes(classes)
        raise


def unregister() -> None:
    """Quita las superposiciones (también la de las restricciones y el alzado de un perfil, si están activos) y desregistra
    ``classes``, en orden inverso."""
    try:
        for name in (PROFILE_MODULE, DUMP_MODULE, PLAN_MODULE, ENTITY_MODULE, DESIGN_MODULE, CONSTRAINTS_MODULE):
            lazy = sys.modules.get(name)
            if lazy is not None:
                lazy.unregister()
        for overlay in reversed(_OVERLAYS):
            overlay.unregister()
    finally:
        unregister_classes(classes)
