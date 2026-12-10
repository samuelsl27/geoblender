# SPDX-License-Identifier: GPL-3.0-or-later
"""Las declaraciones de procedencia de los perfiles guardados (spec 028, T11; RF-028-05, RF-028-06; plan 028 §5.2 y §5.8, 1; DIFF-028c).

La parte **ligera** de ``gis.profile_store`` (como ``gis.masks.provenance`` de las máscaras): los dos tipos de operación, sus ajustes, las
órdenes que los lanzan y el comienzo del nombre de sus datos. ``bl`` registra :func:`operation_defs` al habilitar con su propio recálculo,
que importa ``gis.profile_store`` al usarlo: habilitar no carga el almacén, el muestreo ni la cadena de recálculo de la procedencia
(RNF-001-03). ``gis.profile_store`` toma de aquí todo esto y su ``OPERATIONS`` es :func:`operation_defs` con ``recompute_profile``.

- :data:`PROFILE` (``gis.profile``): un perfil o una serie **del proyecto** (todas sus superficies y la capa de su traza lo son);
- :data:`PROFILE_VERSION` (``gis.profile_version``): **de la versión activa**, si alguna superficie o la capa es de ella o está congelada
  en la revisión de la que parte (sus tablas llevan ``_<vNN>``).

Python puro (nivel 2).
"""

from __future__ import annotations

from ..core.provenance.contract import OperationDef, RecomputeFunction, SettingDef

__all__ = [
    "COMMANDS",
    "DRAW_COMMAND",
    "FAMILY",
    "MODULE",
    "OPEN_COMMAND",
    "OP_TYPES",
    "OP_VERSION",
    "PREFIX",
    "PROFILE",
    "PROFILE_VERSION",
    "SAVE_COMMAND",
    "SERIES_COMMAND",
    "SETTINGS",
    "TRACE_SUFFIX",
    "operation_defs",
]

MODULE = "gis"
OP_VERSION = "1.0"
"""La versión del algoritmo de los dos tipos (sube cuando un cambio puede mover una cota, RF-008-24)."""
PROFILE = "gis.profile"
"""El perfil (o la serie) **del proyecto**: todas sus superficies y la capa de su traza son del proyecto."""
PROFILE_VERSION = "gis.profile_version"
"""El perfil (o la serie) **de una versión**: alguna superficie (o la capa) es de la versión activa o está congelada en la revisión de
la que parte (DIFF-028c); sus tablas llevan ``_<vNN>``."""
OP_TYPES: tuple[str, ...] = (PROFILE, PROFILE_VERSION)
DRAW_COMMAND = "geoblender.gis_draw_profile"
SERIES_COMMAND = "geoblender.gis_create_profile_series"
COMMANDS: tuple[str, ...] = (DRAW_COMMAND, SERIES_COMMAND)
"""Las órdenes que guardan un perfil o una serie (plan §5.3): la herramienta de perfil, con «Guardar perfil» al pulsar Intro, y la serie
(T12)."""
SAVE_COMMAND = "geoblender.gis_save_profile"
"""«Guardar perfil…» (interna, T11): el diálogo del nombre que abre Intro en la herramienta de perfil."""
OPEN_COMMAND = "geoblender.gis_open_profile"
"""«Abrir el perfil en el alzado» (interna, T11): el botón de la ficha de un perfil guardado."""

FAMILY = "prf"
PREFIX = f"{MODULE}_{FAMILY}_"
"""El comienzo del nombre de los datos de un perfil: ``gis_prf_``."""
TRACE_SUFFIX = "_trace"
"""El final del nombre del dato de las trazas de un perfil (``gis_prf_<nombre>_trace``): el que se carga en la vista."""

SETTINGS: tuple[SettingDef, ...] = (
    SettingDef("step_m", "Sampling step", unit="m"),
    SettingDef("start_m", "Initial chainage", unit="m"),
    SettingDef("spacing_m", "Spacing between cross sections", unit="m"),
    SettingDef("left_m", "Half-width to the left", unit="m"),
    SettingDef("right_m", "Half-width to the right", unit="m"),
    SettingDef("longitudinal", "Longitudinal profile", choices=((True, "Yes"), (False, "No"))),
)
"""Los ajustes que enseña la procedencia de un perfil (RF-008-29): el paso de muestreo y, de una serie, la abscisa inicial, el paso entre
transversales, los semianchos y el longitudinal. Ni el nombre, ni la traza, ni las superficies (son sus entradas)."""


def operation_defs(recompute: RecomputeFunction | None = None) -> tuple[OperationDef, ...]:
    """Los dos tipos de operación de un perfil (DIFF-028c) con la función de recálculo ``recompute`` (la de ``gis.profile_store`` o la
    de ``bl``, que la importa al usarla) y sin función de reproducir (al reproducir una revisión se toma lo congelado)."""
    return (
        OperationDef(PROFILE, OP_VERSION, MODULE, "Profile of surfaces", True, commands=COMMANDS, recompute=recompute,
                     settings=SETTINGS),
        OperationDef(PROFILE_VERSION, OP_VERSION, MODULE, "Profile of surfaces of a version", True, scope="version",
                     commands=COMMANDS, recompute=recompute, settings=SETTINGS),
    )
