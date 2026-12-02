# SPDX-License-Identifier: GPL-3.0-or-later
"""Dónde y con qué texto se rotulan las fases y los avances en la vista 3D (spec 022, T60; H3-4; RF-022-18, RF-022-19, RF-022-30; UI-28, UI-31).

Dos funciones **puras** (sin ``bpy`` ni ``blf``), de dominio, que usan los objetos ``PHASE`` y ``ADVANCE`` de la escena (``bl.scene.phase_views``) y la vista previa del plan (``bl.draw.plan``):

- :func:`interior_point` da **un punto de dentro** de lo que se rotula (una fase con sus huecos, el área de un avance): el medio del tramo más ancho de una recta horizontal que la cruza, con la regla de
  par e impar (los huecos y las partes sueltas salen solos). **No es el centroide** (el de una «L», de un anillo o de una fase con un hueco cae fuera de ella): un rótulo en el origen de la escena, o en un hueco,
  no dice de quién es.
- :func:`bounded` acorta un texto largo a como mucho :data:`MAX_LABEL_CHARS` caracteres (un hallazgo se escribe con su detalle en la ventana de hallazgos; en la vista solo hace falta saber qué es y dónde:
  una línea de 600 px cruzaba la vista). Corta en una palabra y acaba en «…».

Las coordenadas son las que se den (absolutas float64 o locales): la geometría no se cambia ni se redondea. Python puro con numpy (nivel 9).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

__all__ = ["MAX_LABEL_CHARS", "bounded", "interior_point"]

MAX_LABEL_CHARS = 48
"""Lo que mide como mucho un rótulo de hallazgo en la vista (de dibujo, no un dato minero): unos 340 px a la escala 1,0."""
_ROWS = (0.5, 0.25, 0.75, 0.375, 0.625, 0.125, 0.875)
"""Dónde se cruza lo rotulado (fracción de su alto, de abajo a arriba): se elige el cruce de tramo más ancho."""
_ELLIPSIS = "…"


def bounded(text: str, limit: int = MAX_LABEL_CHARS) -> str:
    """``text`` en una sola línea y de ``limit`` caracteres como mucho: el mismo si cabe; si no, cortado en el último espacio que deja al menos la mitad del texto (o en el límite) y con «…» al final. ``ValueError``
    (error del programa) si ``limit`` no es un entero de 2 o más."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 2:
        raise ValueError(f"el largo de un rótulo es un entero de 2 o más, no {limit!r}")
    one = " ".join(str(text).split())
    if len(one) <= limit:
        return one
    room = limit - len(_ELLIPSIS)
    cut = one[:room]
    space = cut.rfind(" ")
    if space >= room // 2:
        cut = cut[:space]
    return cut.rstrip(" ,;:.·-") + _ELLIPSIS


def _widest(edges_a: np.ndarray, edges_b: np.ndarray, height: float) -> tuple[float, float] | None:
    """El tramo más ancho (anchura, x del medio) de la recta ``y = height`` dentro de lo que cercan las aristas ``a → b`` (par e impar), o ``None`` si no la cruza."""
    low = np.minimum(edges_a[:, 1], edges_b[:, 1])
    high = np.maximum(edges_a[:, 1], edges_b[:, 1])
    cross = (low <= height) & (height < high)  # intervalo semiabierto: un vértice sobre la recta cuenta una sola vez
    if int(cross.sum()) < 2:
        return None
    a, b = edges_a[cross], edges_b[cross]
    xs = np.sort(a[:, 0] + (height - a[:, 1]) / (b[:, 1] - a[:, 1]) * (b[:, 0] - a[:, 0]))
    spans = xs[1::2] - xs[0:-1:2] if len(xs) % 2 == 0 else None
    if spans is None or not len(spans):
        return None
    best = int(np.argmax(spans))
    if spans[best] <= 0.0:
        return None
    return float(spans[best]), float((xs[2 * best] + xs[2 * best + 1]) / 2.0)


def interior_point(rings: Sequence[Any]) -> tuple[float, float]:
    """Un punto ``(x, y)`` **dentro** de lo que cercan ``rings`` (anillos ``(k, 2)`` abiertos o cerrados: un anillo exterior, sus huecos y las demás partes; par e impar): el medio del tramo más ancho de
    entre siete rectas horizontales que lo cruzan. Determinista. ``ValueError`` si no hay ningún anillo o lo cercado no tiene superficie (los anillos se tocan en una línea): quien llama usa entonces un vértice."""
    arrays = [np.asarray(ring, dtype=np.float64)[:, :2] for ring in rings if len(ring) >= 3]
    if not arrays:
        raise ValueError("no hay ningún anillo de 3 vértices o más del que sacar un punto interior")
    starts = np.concatenate(arrays)
    ends = np.concatenate([np.roll(ring, -1, axis=0) for ring in arrays])
    bottom, top = float(starts[:, 1].min()), float(starts[:, 1].max())
    best: tuple[float, float, float] | None = None
    for fraction in _ROWS:
        height = bottom + fraction * (top - bottom)
        found = _widest(starts, ends, height)
        if found is not None and (best is None or found[0] > best[0]):
            best = (found[0], found[1], height)
    if best is None:
        raise ValueError("lo cercado por los anillos no tiene superficie: no hay punto interior")
    return (best[1], best[2])
