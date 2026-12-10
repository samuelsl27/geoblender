# SPDX-License-Identifier: GPL-3.0-or-later
"""El catálogo de capas de exportación y los colores ACI (spec 028, T23; RF-028-20, RF-028-21; D-6 de la 028 y D-7 de la 023; plan 028 §5.7
P-4).

**Un solo catálogo para la 028 y la 023** (D-6 de la 028, D-7 de la 023): por cada tipo de dato que se entrega por capas, el nombre de su
capa y su color ACI (el índice de color de AutoCAD), :data:`DEFAULT_CATALOG`:

- las curvas y las líneas de rotura de un diseño (D-6): ``CURVAS_1M`` 8, ``CURVAS_5M_MAESTRAS`` 7, ``ROTURA_CABEZA`` 5, ``ROTURA_PIE`` 1,
  ``ROTURA_BORDE_EXCAVACION`` 30, ``ROTURA_BORDE_RELLENO`` 3, ``ROTURA_BORDE_PLATAFORMA`` 6 y ``ROTURA_RAMPA`` 2;
- lo demás (D-7 de la 023): ``CORTA_PIE`` 1, ``CORTA_CRESTA`` 5, ``CORTA_LINEA_CIELO`` 6, ``PISTA_EJE`` 2, ``PISTA_BORDE`` 8, ``FASE`` 4,
  ``AVANCE`` 140, ``ESCOMBRERA`` 3, ``LIMITE_LEGAL`` 1, ``PERIMETRO_ACTUACION`` 30, ``PUNTOS`` 7 y ``SUPERFICIE`` 9.

Es el catálogo **por defecto**: la 023 lo hará parámetro del proyecto ADOPTADO y editable con motivo (RF-023-23), con estos valores de
partida. Vive en ``gis`` (nivel 2) para que lo usen sin romper la dirección de los paquetes ``design`` (el GeoPackage de las curvas y las
roturas, ``design.breakline_export``), ``interop`` (el DXF de la 023, nivel 10) y ``bl``.

**ACI → RGB** (P-4: QGIS no lee ACI): :data:`ACI_RGB`, la tabla de los 255 colores que aplica GDAL —y con él QGIS— al leer un DXF, para que
una capa del GeoPackage se vea en QGIS del mismo color que la misma capa de un DXF; el 7 («blanco o negro» según el fondo) es negro, el del
papel blanco. Python puro, sin dependencias (nivel 2).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

__all__ = ["ACI_RGB", "CatalogLayer", "DEFAULT_CATALOG", "aci_rgb", "layer"]

_ACI_HEX: tuple[int, ...] = (
    0xFF0000, 0xFFFF00, 0x00FF00, 0x00FFFF, 0x0000FF, 0xFF00FF, 0x000000, 0x7F7F7F, 0xBFBFBF, 0xFF0000, 0xFF7F7F, 0xA50000, 0xA55252,
    0x7F0000, 0x7F3F3F, 0x4C0000, 0x4C2626, 0x260000, 0x261313, 0xFF3F00, 0xFF9F7F, 0xA52900, 0xA56752, 0x7F1F00, 0x7F4F3F, 0x4C1300,
    0x4C2F26, 0x260900, 0x261713, 0xFF7F00, 0xFFBF7F, 0xA55200, 0xA57C52, 0x7F3F00, 0x7F5F3F, 0x4C2600, 0x4C3926, 0x261300, 0x261C13,
    0xFFBF00, 0xFFDF7F, 0xA57C00, 0xA59152, 0x7F5F00, 0x7F6F3F, 0x4C3900, 0x4C4226, 0x261C00, 0x262113, 0xFFFF00, 0xFFFF7F, 0xA5A500,
    0xA5A552, 0x7F7F00, 0x7F7F3F, 0x4C4C00, 0x4C4C26, 0x262600, 0x262613, 0xBFFF00, 0xDFFF7F, 0x7CA500, 0x91A552, 0x5F7F00, 0x6F7F3F,
    0x394C00, 0x424C26, 0x1C2600, 0x212613, 0x7FFF00, 0xBFFF7F, 0x52A500, 0x7CA552, 0x3F7F00, 0x5F7F3F, 0x264C00, 0x394C26, 0x132600,
    0x1C2613, 0x3FFF00, 0x9FFF7F, 0x29A500, 0x67A552, 0x1F7F00, 0x4F7F3F, 0x134C00, 0x2F4C26, 0x092600, 0x172613, 0x00FF00, 0x7FFF7F,
    0x00A500, 0x52A552, 0x007F00, 0x3F7F3F, 0x004C00, 0x264C26, 0x002600, 0x132613, 0x00FF3F, 0x7FFF9F, 0x00A529, 0x52A567, 0x007F1F,
    0x3F7F4F, 0x004C13, 0x264C2F, 0x002609, 0x132617, 0x00FF7F, 0x7FFFBF, 0x00A552, 0x52A57C, 0x007F3F, 0x3F7F5F, 0x004C26, 0x264C39,
    0x002613, 0x13261C, 0x00FFBF, 0x7FFFDF, 0x00A57C, 0x52A591, 0x007F5F, 0x3F7F6F, 0x004C39, 0x264C42, 0x00261C, 0x132621, 0x00FFFF,
    0x7FFFFF, 0x00A5A5, 0x52A5A5, 0x007F7F, 0x3F7F7F, 0x004C4C, 0x264C4C, 0x002626, 0x132626, 0x00BFFF, 0x7FDFFF, 0x007CA5, 0x5291A5,
    0x005F7F, 0x3F6F7F, 0x00394C, 0x26424C, 0x001C26, 0x132126, 0x007FFF, 0x7FBFFF, 0x0052A5, 0x527CA5, 0x003F7F, 0x3F5F7F, 0x00264C,
    0x26394C, 0x001326, 0x131C26, 0x003FFF, 0x7F9FFF, 0x0029A5, 0x5267A5, 0x001F7F, 0x3F4F7F, 0x00134C, 0x262F4C, 0x000926, 0x131726,
    0x0000FF, 0x7F7FFF, 0x0000A5, 0x5252A5, 0x00007F, 0x3F3F7F, 0x00004C, 0x26264C, 0x000026, 0x131326, 0x3F00FF, 0x9F7FFF, 0x2900A5,
    0x6752A5, 0x1F007F, 0x4F3F7F, 0x13004C, 0x2F264C, 0x090026, 0x171326, 0x7F00FF, 0xBF7FFF, 0x5200A5, 0x7C52A5, 0x3F007F, 0x5F3F7F,
    0x26004C, 0x39264C, 0x130026, 0x1C1326, 0xBF00FF, 0xDF7FFF, 0x7C00A5, 0x9152A5, 0x5F007F, 0x6F3F7F, 0x39004C, 0x42264C, 0x1C0026,
    0x211326, 0xFF00FF, 0xFF7FFF, 0xA500A5, 0xA552A5, 0x7F007F, 0x7F3F7F, 0x4C004C, 0x4C264C, 0x260026, 0x261326, 0xFF00BF, 0xFF7FDF,
    0xA5007C, 0xA55291, 0x7F005F, 0x7F3F6F, 0x4C0039, 0x4C2642, 0x26001C, 0x261321, 0xFF007F, 0xFF7FBF, 0xA50052, 0xA5527C, 0x7F003F,
    0x7F3F5F, 0x4C0026, 0x4C2639, 0x260013, 0x26131C, 0xFF003F, 0xFF7F9F, 0xA50029, 0xA55267, 0x7F001F, 0x7F3F4F, 0x4C0013, 0x4C262F,
    0x260009, 0x261317, 0x545454, 0x767676, 0x989898, 0xBABABA, 0xDCDCDC, 0xFFFFFF,
)

ACI_RGB: tuple[tuple[int, int, int] | None, ...] = (None, *((value >> 16, (value >> 8) & 0xFF, value & 0xFF) for value in _ACI_HEX))
"""El color RGB de cada índice ACI, de 1 a 255 (el 0, «por bloque», no es un color: ``None``), el que aplica GDAL al leer un DXF."""


def aci_rgb(index: int) -> tuple[int, int, int]:
    """El color ``(r, g, b)`` del índice ACI ``index`` (de 1 a 255; :data:`ACI_RGB`). ``ValueError`` si no es uno de ellos."""
    if isinstance(index, bool) or not isinstance(index, int) or not 1 <= index <= 255:
        raise ValueError(f"un color ACI es un entero de 1 a 255, no {index!r}")
    found = ACI_RGB[index]
    assert found is not None
    return found


@dataclass(frozen=True, slots=True)
class CatalogLayer:
    """Una capa del catálogo: el tipo de dato (``key``), el nombre de su capa (``name``) y su color ACI (``aci``)."""

    key: str
    name: str
    aci: int

    def __post_init__(self) -> None:
        if not self.key or not self.name:
            raise ValueError("una capa del catálogo tiene su tipo y su nombre")
        aci_rgb(self.aci)

    @property
    def rgb(self) -> tuple[int, int, int]:
        """Su color en RGB (:func:`aci_rgb`)."""
        return aci_rgb(self.aci)


_DECLARED: tuple[tuple[str, str, int], ...] = (
    # D-6 de la 028: las curvas y las líneas de rotura de un diseño.
    ("contours", "CURVAS_1M", 8),
    ("index_contours", "CURVAS_5M_MAESTRAS", 7),
    ("crest", "ROTURA_CABEZA", 5),
    ("toe", "ROTURA_PIE", 1),
    ("ramp", "ROTURA_RAMPA", 2),
    ("edge_cut", "ROTURA_BORDE_EXCAVACION", 30),
    ("edge_fill", "ROTURA_BORDE_RELLENO", 3),
    ("platform", "ROTURA_BORDE_PLATAFORMA", 6),
    # D-7 de la 023: lo demás.
    ("pit_toe", "CORTA_PIE", 1),
    ("pit_crest", "CORTA_CRESTA", 5),
    ("pit_skyline", "CORTA_LINEA_CIELO", 6),
    ("road_axis", "PISTA_EJE", 2),
    ("road_edge", "PISTA_BORDE", 8),
    ("phase", "FASE", 4),
    ("advance", "AVANCE", 140),
    ("dump", "ESCOMBRERA", 3),
    ("legal_limit", "LIMITE_LEGAL", 1),
    ("action_perimeter", "PERIMETRO_ACTUACION", 30),
    ("points", "PUNTOS", 7),
    ("surface", "SUPERFICIE", 9),
)

DEFAULT_CATALOG: Mapping[str, CatalogLayer] = MappingProxyType({key: CatalogLayer(key, name, aci) for key, name, aci in _DECLARED})
"""El catálogo por defecto (D-6 de la 028 y D-7 de la 023), por tipo de dato."""


def layer(key: str, catalog: Mapping[str, CatalogLayer] | None = None) -> CatalogLayer:
    """La capa del tipo ``key`` en ``catalog`` (por defecto, :data:`DEFAULT_CATALOG`). ``KeyError`` si no está."""
    found = (DEFAULT_CATALOG if catalog is None else catalog).get(key)
    if found is None:
        raise KeyError(f"el catálogo de capas no tiene el tipo «{key}»")
    return found
