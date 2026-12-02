# SPDX-License-Identifier: GPL-3.0-or-later
"""El formato de las cantidades de las fases y los avances (spec 022, T53; hallazgo A-4; RF-022-22; UI-07).

Un solo formato por magnitud en todo R-50 —la ficha, el panel y los resúmenes, la ventana de hallazgos, los hallazgos del dominio y el aviso de capacidad—: **el de** :mod:`core.magnitudes` **para las
áreas (m², dos decimales: un hueco de 3,25 m² y un solape de 0,60 m² no se pueden leer «3» y «1», RF-022-04) y los volúmenes (m³, un decimal)**, con el separador de miles y la marca decimal del idioma
de Geoblender; lo demás (toneladas, longitudes, porcentajes, relaciones), el de la 011 (:data:`reserves.table.DECIMALS`, RF-011-23), y la hectárea, con dos decimales. **La 011 conserva sus decimales
en sus propias ventanas** (RF-011-23: los m³ de sus tablas, sin decimales): la 022 no los cambia.

Python puro (nivel 10).
"""

from __future__ import annotations

from ..core.i18n import format_number
from .table import quantity_text as table_quantity_text

__all__ = ["AREA", "VOLUME", "quantity_text"]

AREA = "m2"
"""El código de la unidad de las áreas (``core.units``)."""
VOLUME = "m3"
"""El código de la unidad de los volúmenes (``core.units``)."""


def quantity_text(value: float, unit: str) -> str:
    """``value`` (en la unidad ``unit``: ``m2``, ``m3``, ``ha``, o una de :data:`reserves.table.DECIMALS`) con su formato único y su unidad, en el idioma de Geoblender («2,80 m²», «33 538,4 m³»).
    Un valor que no es finito o una unidad que no es de las tablas: :class:`ValueError` (un fallo del programa)."""
    from ..core import magnitudes  # al usarlo: habilitar no lo carga (``bl.ui.plan_panels`` importa este módulo al registrarse)

    if unit == AREA:
        return magnitudes.format("area", _finite(value))
    if unit == VOLUME:
        return magnitudes.format("volume", _finite(value))
    if unit == "ha":
        return f"{format_number(_finite(value), 2)} ha"
    return table_quantity_text(value, unit)


def _finite(value: float) -> float:
    found = float(value)
    if found != found or found in (float("inf"), float("-inf")):
        raise ValueError("el valor es un número finito")
    return found
