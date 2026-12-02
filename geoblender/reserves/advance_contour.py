# SPDX-License-Identifier: GPL-3.0-or-later
"""El contorno fijado a mano de un avance (spec 022, T15 y T58; HU-022-2; RF-022-14; plan 022 §5.4 A9, H-10; DIFF-022 4; D-9; ADR-0034).

La persona corrige en QGIS el polígono del **área avanzada** de un avance (la capa ``res_apx_``) y recalcula: ese avance deja de calibrarse y la escalera se mide desde su
borde. :func:`contour_steps` da, para la ventana de un frente, lo que esa medida necesita (:class:`Contour`):

- **La máscara del área.** Una celda es del área avanzada si tiene **al menos la mitad de su área** dentro del polígono (la fracción exacta de ``gis.coverage``, la misma regla
  que las marcas de las fases). Se rasteriza en la **rejilla entera** del trabajo (solo las filas que alcanzan al polígono), no en la ventana: el borde de la ventana no es un
  contorno, y un área que la sale se mide entera.
- **La distancia con signo** ``u`` (``design.advance_distance.signed_distance``: positiva dentro, a media celda de la exacta) sobre esa rejilla entera y recortada a la ventana. **Solo cuenta
  como contorno lo que es borde del área dentro del dominio** (T58, H3-3): lo que está fuera del dominio y lo que nunca se excava (sin dato, o con la final por encima de la partida menos el
  espesor mínimo) se mide como **dentro**, de modo que el lado del dominio por el que se corta el polígono (la capa que escribe «Crear» está recortada a él) no es una cresta y no resta
  excavación cerca de él. Donde no hay contorno en la rejilla (el área la ocupa toda, o ninguna celda) no se deja ``±inf``: ``u`` vale ``±FAR_M`` (``FAR_M`` = 10⁶ m): muy por detrás de la cresta se
  excava hasta la final y muy por delante no se excava nada.
- **La cota del borde** (``edge_ground``, T58): la de la partida en la celda de fuera más próxima a cada celda de dentro. El borde del área no es la cresta de la escalera sino la línea donde
  la cara **corta el terreno**, a ``design.advance_surface.stair_daylight`` metros por detrás de ella: quien mide la escalera necesita esa cota.
- **Lo que se sale del dominio.** El contorno **no se recorta antes de medir** (el borde del dominio no es una cresta: la persona dibuja el área pasada de los lados): el
  fijado solo excava donde actúa el frente, su dominio. Lo que el polígono tiene fuera de él es el **área exacta** de ``contorno − dominio`` (``gis.polygons.overlay``) y su
  centro: el aviso ``res.advance_fixed_clipped`` de quien lo calibra. La capa de entrada no cambia.

El módulo no guarda nada: un generador de mensajes (cada ``yield``, una unidad de ≤ 0,05 s) cuyo valor de retorno es el :class:`Contour`; cerrarlo a mitad no deja nada. Con las
mismas entradas, el mismo resultado bit a bit. Un polígono que no es válido (se corta a sí mismo, un hueco fuera…) es un error del programa (:class:`ValueError`): la preparación
lo rechaza antes con su capa y su campo. Python puro con numpy (nivel 9); de ``design`` solo ``advance_distance``.
"""

from __future__ import annotations

import math
from collections.abc import Generator, Sequence
from contextlib import closing
from dataclasses import dataclass

import numpy as np

from ..design.advance_distance import signed_distance_edge_steps, signed_distance_steps
from ..gis.grid import Grid
from ..gis.polygons import overlay, problems
from .polygons import Polygon, domain_edges, weights
from .volumes import STEP_BUDGET_S

__all__ = ["BAND_ROWS", "CLIP_EPSILON_M2", "FAR_M", "FRACTION", "Contour", "contour_steps"]

FRACTION = 0.5
"""La fracción del área de una celda dentro del polígono para que la celda sea del área avanzada (como las marcas de las fases)."""
FAR_M = 1.0e6
"""La distancia (m) que se da donde la rejilla no tiene contorno: ``+FAR_M`` dentro (se excava hasta la final) y ``−FAR_M`` fuera (no se excava)."""
CLIP_EPSILON_M2 = 1e-6
"""El área (m²) por debajo de la cual lo que el contorno tiene fuera del dominio es el redondeo de la superposición y no se avisa."""
BAND_ROWS = 128
"""Las filas de cada unidad de trabajo al rasterizar el polígono."""
_TIE = 1e-12
"""Lo que se resta a :data:`FRACTION` contra el redondeo (una arista por el centro de una celda da 0,5 o 0,5 − 10⁻¹⁶)."""
_CONTOUR = "contour"
"""El valor con que se unen los polígonos del contorno en un solo dominio."""


@dataclass(frozen=True, slots=True, eq=False)
class Contour:
    """El contorno fijado medido en la ventana de un frente: ``u`` (float64 finito, de solo lectura: la distancia con signo al borde del área **dentro del dominio**, positiva dentro; lo que está
    fuera del dominio o nunca se excava cuenta como dentro), ``inside`` (la máscara del área en la ventana), ``clipped_m2`` (m²: lo que el polígono tiene fuera del dominio del frente, 0 si
    nada), ``clipped_place`` (``(x, y)`` absolutos: el centro de la mayor de esas partes; ``None`` si nada) y ``edge_ground`` (la cota de la partida en la celda de fuera más próxima del borde,
    ``NaN`` en las celdas de fuera y donde no hay borde; ``None`` si no se pidió la partida)."""

    u: np.ndarray
    inside: np.ndarray
    clipped_m2: float
    clipped_place: tuple[float, float] | None
    edge_ground: np.ndarray | None = None


def _same_cell(grid: Grid) -> None:
    if abs(grid.dx - grid.dy) > 1e-9 * max(grid.dx, grid.dy):
        raise ValueError(f"la distancia con signo pide celdas cuadradas, no de {grid.dx} × {grid.dy} m")


def _rows_of(polygons: Sequence[Polygon], grid: Grid) -> tuple[int, int] | None:
    """Las filas de la rejilla que alcanzan al polígono (una de margen); ``None`` si no toca la rejilla."""
    points = np.concatenate([ring for part in polygons for ring in part.rings])
    first = math.floor((grid.north - float(points[:, 1].max())) / grid.dy) - 1
    stop = math.floor((grid.north - float(points[:, 1].min())) / grid.dy) + 2
    west, east = float(points[:, 0].min()), float(points[:, 0].max())
    first, stop = max(first, 0), min(stop, grid.nrows)
    if stop <= first or east < grid.west or west > grid.west + grid.ncols * grid.dx:
        return None
    return first, stop


def _touching_steps(domain: Sequence[Polygon], grid: Grid) -> Generator[str, None, np.ndarray]:
    """Las celdas de la rejilla entera que tocan el dominio (peso > 0: las mismas con las que «Crear» recorta el contorno que escribe), por bandas de filas."""
    touching = np.zeros(grid.shape, dtype=bool)
    span = _rows_of(domain, grid)
    if span is not None:
        edges = domain_edges([Polygon(part.fid, _CONTOUR, part.rings) for part in domain], grid)[0].edges
        for first in range(span[0], span[1], BAND_ROWS):
            band = slice(first, min(first + BAND_ROWS, span[1]))
            found = weights([edges], None, grid, band)
            chosen = (found.domain == 0) & (found.weight > 0.0)
            touching[found.rows[chosen], found.cols[chosen]] = True
            yield "Rasterizando el dominio del contorno fijado…"
    return touching


def contour_steps(polygons: Sequence[Polygon], grid: Grid, window: tuple[slice, slice], domain: Sequence[Polygon], *, ground: np.ndarray | None = None,
                  final: np.ndarray | None = None, min_thickness_m: float = 0.0, budget_s: float = STEP_BUDGET_S) -> Generator[str, None, Contour]:
    """Los pasos de medir el contorno fijado ``polygons`` (absolutos, float64; el área avanzada) sobre la rejilla ``grid`` del trabajo y la ventana ``window`` (filas y columnas
    de ``grid``) de un frente cuyo dominio son los polígonos ``domain`` (las fases del frente): cada ``yield`` es un mensaje y el valor de retorno, el :class:`Contour`.

    ``ground`` (la partida) y ``final`` (la final del frente), de la forma de ``grid`` y en metros, y ``min_thickness_m`` (el espesor mínimo de la 011) dicen qué celdas **nunca se excavan**
    (sin dato, o con la final por encima de la partida menos el espesor mínimo: no son borde de nada) y dan la ``edge_ground`` del contorno; sin ``ground``, el contorno no la trae.

    ``ValueError`` (error del programa) si no hay polígonos, las celdas no son cuadradas, un polígono no es válido o los arrays no son de la forma de la rejilla. Nada se modifica."""
    parts = tuple(polygons)
    if not parts:
        raise ValueError("un avance fijado tiene al menos un polígono")
    _same_cell(grid)
    for name, array in (("la partida", ground), ("la final", final)):
        if array is not None and np.shape(array) != grid.shape:
            raise ValueError(f"{name} es una rejilla {np.shape(array)}, no {grid.shape}")
    invalid = problems([list(part.rings) for part in parts])
    if invalid:
        raise ValueError(f"el contorno fijado no es válido ({invalid[0].problem}): la preparación lo rechaza antes con su capa y su campo")
    inside = np.zeros(grid.shape, dtype=bool)
    span = _rows_of(parts, grid)
    if span is not None:
        edges = domain_edges([Polygon(part.fid, _CONTOUR, part.rings) for part in parts], grid)[0].edges
        for first in range(span[0], span[1], BAND_ROWS):
            band = slice(first, min(first + BAND_ROWS, span[1]))
            found = weights([edges], None, grid, band)
            chosen = (found.domain == 0) & (found.weight >= FRACTION - _TIE)
            inside[found.rows[chosen], found.cols[chosen]] = True
            yield "Rasterizando el contorno fijado…"
    touching = yield from _touching_steps(tuple(domain), grid)
    measured = inside | ~touching  # el borde del dominio no es una cresta: fuera de él, el área sigue
    start = None
    if ground is not None:
        start = np.asarray(ground, dtype=np.float64)
        never = ~np.isfinite(start)
        if final is not None:
            bottom = np.asarray(final, dtype=np.float64)
            with np.errstate(invalid="ignore"):
                never |= ~np.isfinite(bottom) | ((start - bottom) <= min_thickness_m)
        measured |= never
    rows, cols = window
    distance = edge = None
    if start is None:
        steps = signed_distance_steps(measured, grid.dx, budget_s=budget_s)
    else:
        steps = signed_distance_edge_steps(measured, np.where(measured, 0.0, start), grid.dx, budget_s=budget_s)
    with closing(steps):
        for progress in steps:
            if isinstance(progress.result, np.ndarray):
                distance = progress.result
            elif isinstance(progress.result, tuple):
                distance, edge = progress.result
            else:
                yield "Midiendo el contorno fijado…"
    if distance is None:  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("la distancia con signo no dio resultado")
    u = np.clip(distance[rows, cols], -FAR_M, FAR_M)
    u.flags.writeable = False
    mask = np.ascontiguousarray(inside[rows, cols])
    mask.flags.writeable = False
    edge_ground = None
    if edge is not None:
        edge_ground = np.ascontiguousarray(edge[rows, cols])
        edge_ground.flags.writeable = False
    yield "Comprobando el contorno fijado…"
    corner = (grid.west, grid.extent.ymin)
    region = overlay([list(part.rings) for part in parts], [list(part.rings) for part in domain], "difference", origin=corner)
    area = float(region.area_m2)
    if area <= CLIP_EPSILON_M2 or not region.parts:
        return Contour(u, mask, 0.0, None, edge_ground)
    return Contour(u, mask, area, region.parts[0].centroid, edge_ground)
