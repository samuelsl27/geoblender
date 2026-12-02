# SPDX-License-Identifier: GPL-3.0-or-later
"""La colocación sin solapes de los nombres de una vista previa (spec 017, T50; hallazgo H3-3 del H3; HU-017-1; RF-017-26, RF-015-26).

Los nombres de una vista previa se escriben junto a su sitio, en píxeles de la región de la Vista 3D. Con la vista lejos (520 m de distancia en el H3) los de un origen y su primer tramo, o los de
un tramo de 1 m y el siguiente, caen unos sobre otros y no se leen. :func:`place_labels` dice **cuáles se dibujan**: se ponen primero los de más rango (los que no tienen rango, siempre) y, entre
los del mismo rango, el primero; el que cae sobre otro ya puesto —sus cajas, de la altura del texto, se solapan: queda a menos de una altura de texto de él y a lo ancho del otro— se salta. Lo que
se salta no se pierde: sigue en el resumen de la vista previa. :func:`spread_labels` (spec 022, T62; M-6) hace lo mismo **desplazando** el nombre que estorba hasta un sitio libre cercano en lugar de
saltarlo: lo usan los rótulos de las fases y los avances de la escena, que son pocos y no deben desaparecer.

Es una función **pura** (listas de números, sin ``bpy`` ni ``blf``: quien la llama mide los textos), de dominio, para probarla con posiciones a mano. No cambia ninguna cifra ni ningún cálculo: solo
decide qué nombre se escribe.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

__all__ = ["DEFAULT_SPREAD_STEPS", "place_labels", "spread_labels"]

DEFAULT_SPREAD_STEPS = 3
"""Cuántas alturas de texto se aleja como mucho un nombre de su sitio al esquivar a otro (:func:`spread_labels`): lo bastante para que lo amontonado se lea y no tanto que deje de estar junto a lo suyo."""


def place_labels(points: Sequence[tuple[float, float]], widths: Sequence[float], height: float,
                 ranks: Sequence[int | None] | None = None) -> list[int]:
    """Los índices (de menor a mayor) de los nombres que se dibujan de los ``points`` (``(x, y)`` px: la esquina inferior izquierda de la caja de cada texto) de ``widths`` px de ancho y ``height`` px
    de alto, con su rango en ``ranks`` (``None`` en todos si no se da).

    Se ponen primero **los que no tienen rango** (``None``: nunca se saltan, aunque se solapen entre sí) y después los de más rango a menos; entre iguales, el primero (el orden de ``points``). Un
    nombre con rango se salta si su caja se solapa con la de otro ya puesto: la distancia vertical entre los dos es **menor que una altura de texto** y a la vez los intervalos horizontales de los dos
    se montan (dos cajas que solo se tocan no se solapan). ``ValueError`` (error del programa) si las listas no son del mismo largo o la altura no es un número positivo."""
    count = len(points)
    given = [None] * count if ranks is None else list(ranks)
    if len(widths) != count or len(given) != count:
        raise ValueError(f"los sitios, los anchos y los rangos son del mismo largo, no {count}, {len(widths)} y {len(given)}")
    if not (isinstance(height, int | float) and math.isfinite(height) and height > 0.0):
        raise ValueError(f"la altura de un texto es un número positivo, no {height!r}")
    order = sorted(range(count), key=lambda index: (given[index] is not None, -(given[index] or 0), index))
    placed: list[tuple[float, float, float]] = []  # (izquierda, derecha, y) de lo ya puesto
    kept: list[int] = []
    for index in order:
        x, y = float(points[index][0]), float(points[index][1])
        right = x + float(widths[index])
        free = given[index] is None or not any(abs(y - other_y) < height and x < other_right and other_left < right for other_left, other_right, other_y in placed)
        if free:
            placed.append((x, right, y))
            kept.append(index)
    return sorted(kept)


def spread_labels(points: Sequence[tuple[float, float]], widths: Sequence[float], height: float, ranks: Sequence[int | None] | None = None, *,
                  steps: int = DEFAULT_SPREAD_STEPS) -> list[tuple[int, float, float]]:
    """Como :func:`place_labels`, pero **el nombre que caería sobre otro se desplaza en vez de saltarse** (spec 022, T62; M-6): en el H3, el rótulo de una fase y el de un contorno caían en el centro de la
    vista, uno sobre otro, y el de otro contorno quedaba fuera de lo suyo. Devuelve ``(índice, x, y)`` de cada nombre que se dibuja, por índice, con su esquina inferior izquierda **ya desplazada**.

    El orden es el de :func:`place_labels` (**sin ``ranks``, todos con el mismo rango 0**, a diferencia de aquella; primero los que no tienen rango, que **no se mueven nunca**, y luego los de más rango a menos; entre iguales, el primero). Un nombre con rango que
    solapa con otro ya puesto prueba, de uno en uno, los sitios a **una altura de texto más abajo, más arriba, dos más abajo, dos más arriba**… hasta ``steps`` alturas a cada lado, y se queda
    con el primero libre (el que **no se solapa con ninguno ya puesto**, con la misma regla que :func:`place_labels`); si ninguno lo está, se salta (sigue en el resumen o en su ficha). ``ValueError``
    (error del programa) si las listas no son del mismo largo, la altura no es un número positivo o ``steps`` no es un entero de 0 o más."""
    count = len(points)
    given: list[int | None] = [0] * count if ranks is None else list(ranks)
    if len(widths) != count or len(given) != count:
        raise ValueError(f"los sitios, los anchos y los rangos son del mismo largo, no {count}, {len(widths)} y {len(given)}")
    if not (isinstance(height, int | float) and math.isfinite(height) and height > 0.0):
        raise ValueError(f"la altura de un texto es un número positivo, no {height!r}")
    if isinstance(steps, bool) or not isinstance(steps, int) or steps < 0:
        raise ValueError(f"los pasos de desplazamiento son un entero de 0 o más, no {steps!r}")
    order = sorted(range(count), key=lambda index: (given[index] is not None, -(given[index] or 0), index))
    offsets = [0.0]
    for step in range(1, steps + 1):
        offsets += [-step * float(height), step * float(height)]
    placed: list[tuple[float, float, float]] = []
    kept: dict[int, tuple[float, float]] = {}
    for index in order:
        x, base = float(points[index][0]), float(points[index][1])
        right = x + float(widths[index])
        for shift in (offsets if given[index] is not None else offsets[:1]):
            y = base + shift
            if given[index] is None or not any(abs(y - other_y) < height - 1e-9 and x < other_right and other_left < right for other_left, other_right, other_y in placed):
                placed.append((x, right, y))
                kept[index] = (x, y)
                break
    return [(index, kept[index][0], kept[index][1]) for index in sorted(kept)]
