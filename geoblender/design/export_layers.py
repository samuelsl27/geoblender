# SPDX-License-Identifier: GPL-3.0-or-later
"""Las capas del diseño que se exportan a GeoPackage (spec 028, T21; HU-028-3; RF-028-22; plan 028 §5.3 y §5.8, 3; S-3).

Lo que ``design`` apunta en el registro de capas exportables (``gis.export_registry``; lo registra ``bl`` al habilitar y lo quita al deshabilitar):
una familia por capa de líneas de la versión activa, cada una con su ``lister`` (:func:`gis.export_registry.version_layers` con el comienzo del
nombre de sus datos, :data:`SOURCES`) y su ``reader`` (:func:`gis.export_registry.table_layer`, la tabla tal como está guardada):

- ``des_pit``: las polilíneas de pie y de cresta de cada corta, con el eje de sus rampas y, de cada rampa por guía de la 032, su banda, sus revueltas
  y sus rellanos (``des_pit_<vNN>``, ``design.pit_layer``);
- ``des_sky``: la línea de cielo de cada corta (``des_sky_<vNN>``);
- ``des_rax``: los ejes de las pistas de la 017 (``des_rax_<vNN>``, ``design.road_layer``);
- ``des_dcn`` y ``des_dbk``: las curvas de nivel y las líneas de rotura del diseño (spec 028, ``des_dcn_<nombre>_<vNN>`` y
  ``des_dbk_<nombre>_<vNN>``);
- ``des_dumps``: los perímetros de las escombreras y los rellenos de hueco de la 031, que no tienen capa propia: la capa de entidades de la 015
  (``des_enl_<vNN>``) con solo las filas de los destinos del estéril (:data:`DUMP_FILTER`, plan §5.8, 3).

**Ligero** (lo importa ``bl`` al habilitar, RNF-001-03): solo las declaraciones; leer, al usarlo. Python puro (nivel 8).
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from ..core.i18n import tr
from ..gis import export_registry
from ..gis.export_registry import ExportFamily, Where
from . import provenance

__all__ = ["DUMP_FILTER", "EXPORT_FAMILIES", "SOURCES"]

DUMP_FILTER: Where = ("kind = ?", ("dump",))
"""Las filas de la capa de entidades que son destinos del estéril (``EntityKind.DUMP``: la escombrera exterior y el relleno de hueco)."""

_DECLARED: tuple[tuple[str, str, str, Where | None], ...] = (
    ("des_pit", provenance.PIT_LAYER_TABLE, "Pit polylines", None),
    ("des_sky", provenance.PIT_SKY_LAYER_TABLE, "Pit skylines", None),
    ("des_rax", provenance.ROAD_LAYER_TABLE, "Haul road axes", None),
    ("des_dcn", provenance.DESIGN_CONTOURS_TABLE, "Design contour lines", None),
    ("des_dbk", provenance.BREAKLINES_TABLE, "Design break lines", None),
    ("des_dumps", provenance.ENTITY_MAP_TABLE, "Dump and backfill perimeters", DUMP_FILTER),
)
SOURCES: Mapping[str, str] = MappingProxyType({code: provenance.FAMILIES_BY_CODE[table].prefix for code, table, _label, _where in _DECLARED})
"""El comienzo del nombre de los datos de cada familia (``des_pit_``; el dato sin nombre, ``des_pit``, también)."""


def _family(code: str, label: str, where: Where | None) -> ExportFamily:
    prefix = SOURCES[code]

    def lister(project: Any, version_uid: str) -> tuple[Any, ...]:
        return export_registry.version_layers(project, version_uid, prefix, where=where)

    def reader(project: Any, record: Any) -> Any:
        return export_registry.table_layer(project, record, tr(label), where=where)

    lister.__qualname__ = f"lister_{code}"
    reader.__qualname__ = f"reader_{code}"
    return ExportFamily(code, label, lister, reader)


EXPORT_FAMILIES: tuple[ExportFamily, ...] = tuple(_family(code, label, where) for code, _table, label, where in _DECLARED)
"""Las familias que registra ``bl``, en este orden."""
