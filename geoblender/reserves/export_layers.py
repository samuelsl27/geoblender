# SPDX-License-Identifier: GPL-3.0-or-later
"""Las capas de las fases y los avances que se exportan a GeoPackage (spec 028, T21; HU-028-3; RF-028-22; plan 028 §5.3; S-3).

Lo que ``reserves`` apunta en el registro de capas exportables (``gis.export_registry``; lo registra ``bl`` al habilitar y lo quita al
deshabilitar): una familia por capa de la versión activa, con su ``lister`` (:func:`gis.export_registry.version_layers` con el comienzo del nombre de
sus datos, :data:`SOURCES`) y su ``reader`` (:func:`gis.export_registry.table_layer`, la tabla tal como está guardada):

- ``res_phs``: los contornos de las fases de la 022 (``res_phs_<código>_<vNN>``, ``reserves.phases_layer``; ``MULTIPOLYGON``);
- ``res_pad``: los contornos de los avances de la 022 (``res_pad_<plan>_<vNN>``, ``reserves.advance_layer``; ``MULTILINESTRING``);
- ``res_arl``: de cada rampa por guía de la 032 en un avance, su eje, su banda, sus revueltas y sus rellanos con Z (``res_arl_<plan>_<vNN>``).

**Ligero** (lo importa ``bl`` al habilitar, RNF-001-03): solo las declaraciones; leer, al usarlo. Python puro (nivel 9).
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from ..core.i18n import tr
from ..gis import export_registry
from ..gis.export_registry import ExportFamily
from . import provenance

__all__ = ["EXPORT_FAMILIES", "SOURCES"]

_DECLARED: tuple[tuple[str, str, str], ...] = (
    ("res_phs", provenance.PHASE_LAYER, "Phase contours"),
    ("res_pad", provenance.ADVANCE_CONTOURS, "Advance contours"),
    ("res_arl", provenance.ADVANCE_RAMPS, "Guide ramps of the advances"),
)
SOURCES: Mapping[str, str] = MappingProxyType({code: provenance.FAMILIES_BY_CODE[table].prefix for code, table, _label in _DECLARED})
"""El comienzo del nombre de los datos de cada familia (``res_phs_``)."""


def _family(code: str, label: str) -> ExportFamily:
    prefix = SOURCES[code]

    def lister(project: Any, version_uid: str) -> tuple[Any, ...]:
        return export_registry.version_layers(project, version_uid, prefix)

    def reader(project: Any, record: Any) -> Any:
        return export_registry.table_layer(project, record, tr(label))

    lister.__qualname__ = f"lister_{code}"
    reader.__qualname__ = f"reader_{code}"
    return ExportFamily(code, label, lister, reader)


EXPORT_FAMILIES: tuple[ExportFamily, ...] = tuple(_family(code, label) for code, _table, label in _DECLARED)
"""Las familias que registra ``bl``, en este orden."""
