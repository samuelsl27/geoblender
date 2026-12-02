# SPDX-License-Identifier: GPL-3.0-or-later
"""Las bandas dadas y la inserción continua de la rampa por guía en celdas, para las pruebas de la inserción (spec 032, T09; RF-032-09,
RF-032-10; CE-032-01; plan 032 §5.4 A6).

Compone piezas del oráculo a mano (``tests/support/pit_guide_hand.py``, que no se toca: T01) **sin importar nada de ``geoblender``**:

- :func:`band_levels`: las celdas de una banda dada como piezas de ``hand.axis_pieces`` (centro dentro; la cota de la pieza, la menor
  donde se solapan; ``NaN`` fuera).
- :func:`split_at_levels`: las piezas partidas por las cotas de las bermas que cruzan (la iso-línea de una pieza es perpendicular a su eje).
- :func:`continuous_insertion`: la inserción «ampliar» **continua** de A6 sobre una banda que cruza bermas: ``mín(S, máx(C, D))`` fuera
  de la banda y su cota en ella. ``C`` es el menor, por grupos de piezas entre dos cotas de berma ``z_k``, del **escalón de corte de la
  013** (``hand.stair``, cara primero) del cono de ``α`` de ese grupo (``hand.inserted`` sobre una superficie infinita: ``mín_q z(q) +
  tan α·|p − q|``, exacto en cada lado de cada pieza): ``hand.stair((cono − z_k)/tan α, z0=z_k)``; dentro de un banco es el cono de
  ``hand.inserted``. ``D`` es la cara de ``α`` que baja desde la banda (``hand.inserted`` «dentro» sobre ``−∞`` con el terreno en ``+∞``).
- :func:`components`, :func:`eroded`, :func:`grown` y :func:`neighbour_tangents`: las piezas conexas de una máscara, su núcleo a un
  radio, su vecindad y las pendientes entre celdas vecinas, para comprobar que una berma sigue entera y que ninguna cara pasa de ``α``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

import numpy as np

from tests.support import pit_guide_hand as hand


def band_levels(pieces: Sequence[hand.BandPiece], points: np.ndarray) -> np.ndarray:
    """La cota de la banda en ``points`` ``(…, 2)``: la menor de las piezas que los contienen; ``NaN`` fuera."""
    level = np.full(points.shape[:-1], np.inf)
    for piece in pieces:
        level = np.where(piece.contains(points), np.minimum(level, piece.level(points)), level)
    return np.where(np.isfinite(level), level, np.nan)


def _length(piece: hand.BandPiece) -> float:
    return float(math.hypot(*(piece.ring[1] - piece.ring[0])))


def split_at_levels(pieces: Sequence[hand.BandPiece], levels: Sequence[float]) -> list[hand.BandPiece]:
    """Las piezas rectangulares de ``hand.axis_pieces`` partidas por las cotas ``levels`` que cruzan por dentro (la misma cota lineal)."""
    found = []
    for piece in pieces:
        length = _length(piece)
        start = piece.z_ref + piece.slope * float((piece.ring[0] - piece.origin) @ piece.direction)
        end = start + piece.slope * length
        cuts = sorted(level for level in levels if min(start, end) < level < max(start, end))
        if not cuts:
            found.append(piece)
            continue
        marks = [0.0, *((level - start) / piece.slope for level in cuts), length]
        side = (piece.ring[3] - piece.ring[0]) / 2.0
        middle = (piece.ring[0] + piece.ring[3]) / 2.0
        for lo, hi in zip(marks, marks[1:]):
            a, b = middle + lo * piece.direction, middle + hi * piece.direction
            found.append(hand.BandPiece(np.array([a - side, b - side, b + side, a + side]), piece.origin, piece.direction, piece.z_ref,
                                        piece.slope))
    return found


def continuous_insertion(points: np.ndarray, pieces: Sequence[hand.BandPiece], surface: Callable[[np.ndarray], np.ndarray], *,
                         height_m: float = hand.HEIGHT_M, tan_face: float = hand.TAN_FACE, anchor_m: float = hand.FLOOR_Z_M
                         ) -> np.ndarray:
    """La inserción «ampliar» continua de A6 en ``points`` (véase el módulo). ``pieces`` ya partidas por las cotas de berma
    (:func:`split_at_levels`): cada una entre dos. El perfil es el de los casos del oráculo (``hand.stair``)."""
    groups: dict[float, list[hand.BandPiece]] = {}
    for piece in pieces:
        middle = piece.level((piece.ring[0] + piece.ring[2]) / 2.0)
        below = anchor_m + math.floor((float(middle) - anchor_m) / height_m) * height_m
        groups.setdefault(below, []).append(piece)
    rising = np.full(points.shape[:-1], np.inf)
    for below, group in groups.items():
        cone = hand.inserted(points, group, lambda p: np.full(p.shape[:-1], np.inf), mode="widen", terrain_z=0.0, tan_face=tan_face)
        rising = np.minimum(rising, hand.stair((cone - below) / tan_face, z0=below, height=height_m, tan_face=tan_face, benches=1000))
    falling = hand.inserted(points, pieces, lambda p: np.full(p.shape[:-1], -np.inf), mode="inside", terrain_z=np.inf, tan_face=tan_face)
    level = band_levels(pieces, points)
    return np.where(np.isfinite(level), level, np.minimum(surface(points), np.maximum(rising, falling)))


def _shifted(mask: np.ndarray, a: int, b: int) -> np.ndarray:
    """``mask`` desplazada ``(a, b)`` celdas (lo que entra, ``False``)."""
    rows, cols = mask.shape
    moved = np.zeros_like(mask)
    moved[max(0, a):rows - max(0, -a), max(0, b):cols - max(0, -b)] = mask[max(0, -a):rows - max(0, a), max(0, -b):cols - max(0, b)]
    return moved


def components(mask: np.ndarray) -> np.ndarray:
    """Las piezas conexas (por las ocho vecinas) de ``mask``: una etiqueta por celda desde 1 (0 fuera)."""
    labels = np.zeros(mask.shape, dtype=np.int64)
    count = 0
    for row, col in np.argwhere(mask):
        if labels[row, col]:
            continue
        count += 1
        labels[row, col] = count
        stack = [(int(row), int(col))]
        while stack:
            r, c = stack.pop()
            for a in range(max(r - 1, 0), min(r + 2, mask.shape[0])):
                for b in range(max(c - 1, 0), min(c + 2, mask.shape[1])):
                    if mask[a, b] and not labels[a, b]:
                        labels[a, b] = count
                        stack.append((a, b))
    return labels


def eroded(mask: np.ndarray, radius_cells: float) -> np.ndarray:
    """Las celdas de ``mask`` cuyo círculo de ``radius_cells`` celdas de radio está entero en ``mask``."""
    found = mask.copy()
    reach = int(math.floor(radius_cells))
    for a in range(-reach, reach + 1):
        for b in range(-reach, reach + 1):
            if a * a + b * b <= radius_cells ** 2:
                found &= _shifted(mask, a, b)
    return found


def grown(mask: np.ndarray) -> np.ndarray:
    """``mask`` y sus ocho vecinas."""
    found = mask.copy()
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            found |= _shifted(mask, a, b)
    return found


def neighbour_tangents(surface: np.ndarray, dx: float) -> list[tuple[np.ndarray, tuple[slice, slice], tuple[slice, slice]]]:
    """Las pendientes (tangentes) entre cada celda y sus vecinas de la derecha, de abajo y de las dos diagonales: ``(pendiente, ventana del
    primero, ventana del segundo)``."""
    rows, cols = surface.shape
    found = []
    for d_row, d_col in ((0, 1), (1, 0), (1, 1), (1, -1)):
        first = (slice(0, rows - d_row), slice(max(0, -d_col), cols - max(0, d_col)))
        second = (slice(d_row, rows), slice(max(0, d_col), cols - max(0, -d_col)))
        found.append((np.abs(surface[first] - surface[second]) / (dx * math.hypot(d_row, d_col)), first, second))
    return found


def steepest(surface: np.ndarray, dx: float, where: np.ndarray) -> float:
    """La mayor pendiente entre dos celdas vecinas de las que alguna está en ``where``."""
    worst = 0.0
    for slope, first, second in neighbour_tangents(surface, dx):
        pick = where[first] | where[second]
        if pick.any():
            worst = max(worst, float(np.max(slope[pick])))
    return worst
