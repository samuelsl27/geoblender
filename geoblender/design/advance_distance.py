# SPDX-License-Identifier: GPL-3.0-or-later
"""La distancia del frente de un avance (spec 022, T13; RF-022-10, RF-022-14, RF-022-16; plan 022 A8, A9 bis, H-10, P-5, §2.1, §9; ADR-0034).

Es una de las tres piezas de ``design`` que ``reserves`` puede llamar (``advance_surface``, ``advance_distance`` y
``advance_check``): **solo habla de arrays y de números** (máscaras, celdas, el lado de la celda en metros).

- **La distancia por el recinto** (:func:`geodesic_steps`; RF-022-10, modo «por distancia»). ``s`` es la longitud del camino
  más corto, **en planta y sin salir de la máscara del dominio del frente**, desde las celdas de arranque (un punto es una
  celda; una línea, las celdas que cruza) hasta el centro de cada celda: ``s = 0`` en el arranque y NaN en lo que no es del
  dominio o a lo que no se llega. Es un **Dijkstra con** ``heapq`` (un bucle de Python por nodo extraído; plan §2.1 y §9, la
  excepción menor al principio 9) sobre listas planas con un marco, **por pasos de** ``budget_s`` **como mucho** (0,05 s;
  la unidad son :data:`NODES_PER_UNIT` nodos extraídos y ``pace_progress`` las agrupa) y con progreso. Cerrar el generador a
  mitad no deja nada (solo guarda listas locales), y con las mismas entradas el resultado es el mismo bit a bit (el orden de
  la cola es ``(coste, nodo)``; las semillas, ordenadas y sin repetir).

  *Los pasos.* Un paso va de un centro de celda al de otra y **vale si todas las celdas que toca el segmento están en el
  dominio** (con un pelo de ancho: una diagonal necesita también las dos celdas de sus lados, de modo que **no se cuela
  entre dos celdas de muro que se tocan en una esquina**, y un paso «de caballo» necesita las dos que atraviesa). Por eso lo
  alcanzado es exactamente la **componente 4-conexa** de las semillas. Los 8 vecinos son los pasos de la torre y del alfil;
  los 16, además los ocho de caballo ``(±1, ±2)`` y ``(±2, ±1)``, de longitud ``√5`` celdas.

  *Elección de los 8 o los 16 vecinos (P-5).* La mide la T13: el error relativo frente a la euclídea en un dominio convexo
  (161 × 161 celdas, un punto de arranque, las celdas a ≥ 12 celdas de él; un camino por pasos nunca es más corto que la
  recta) y el coste de un frente de 400.000 celdas (500 × 800, un punto o una línea de arranque; el Python de Blender):

  - **8 vecinos:** error máximo **8,24 %** (el del octil, a 22,5°) y p99 8,24 %; **0,43 s** con un punto (0,59 s con una
    línea); el paso más largo, ≈ 25 ms.
  - **16 vecinos:** error máximo **2,75 %** y p99 2,75 % (el teórico de los pasos de caballo,
    ``2·sen 13,28° / sen 26,57° − 1``); **0,66 s** con un punto (0,80 s con una línea); el paso más largo, ≈ 30 ms.

  **Se eligen 16:** cuestan 1,5 veces lo que 8 y muy por debajo de los 3 s del umbral del plan, y el error máximo se divide por
  tres. (El ≈ 1,5 % que estimaba el plan era una cifra aproximada: con los 16 rumbos de la 017 el máximo es 2,75 %.) El campo ``s`` **es** el que define el frente (se calibra sobre él: RF-022-12), así que su error frente a la euclídea no
  mueve ninguna cifra; solo cambia el aspecto del contorno de un avance «por distancia». Desde una **línea** de arranque la
  distancia en perpendicular es exacta con cualquier vecindad (es la recta), y con una línea perpendicular al azimut da el
  mismo ``s`` que :func:`design.advance_surface.coordinate_azimuth`.

- **La distancia con signo** (:func:`signed_distance_steps`; RF-022-14, H-10). Para un avance fijado a mano, ``u`` es la
  distancia con signo al **contorno del área avanzada**: positiva dentro y negativa fuera. Se da la **máscara** de las celdas
  del área (el centro dentro del polígono que edita la persona, ``gis.polygons`` / la capa ``res_apx_``) y el contorno es el
  borde de la máscara, a media celda entre un centro de dentro y uno de fuera: dentro, ``+(d − g/2)`` con ``d`` la distancia
  euclídea **exacta** (``grids.nearest_value_steps``, entre centros de celda) a la celda de fuera más próxima; fuera,
  ``−(d − g/2)`` con ``d`` la distancia a la celda de dentro más próxima. Está a **media celda** (``g/2``) de la distancia
  exacta al contorno de la máscara (exacta a lo largo de un eje, hasta ``g/2`` en una esquina), y la **cresta** de la
  escalera cae en el contorno (``u = 0`` entre las celdas de dentro y de fuera). Si el área ocupa toda la rejilla (o ninguna
  celda), no hay contorno: ``+inf`` (``−inf``) en toda ella y quien llama decide; el borde de la rejilla no es un contorno.

- **El valor del borde** (:func:`signed_distance_edge_steps`; T58). La misma distancia y, en cada celda de dentro, el valor de otra rejilla (la cota del terreno) en la celda de fuera más próxima:
  la que está pegada al borde del área. Con ella la escalera de un contorno fijado se mide desde donde corta el terreno (``advance_surface.stair_daylight``) y no desde su cresta.

- **Cómo se usa con la escalera** (:func:`design.advance_surface.stair`). Con ``d`` la posición del frente, ``u = d − s``
  (``s`` por el recinto o por azimut, es lo mismo para la escalera) o ``u = signed_distance`` (contorno fijado: ahí no hay
  ``d``): ``tread = stair(u, …)`` y ``excavation(start, final, tread)`` (con un contorno fijado, ``u`` es la distancia con signo **más** ``stair_daylight`` de la cota del borde: T58). Con una línea de arranque perpendicular al azimut y
  un recinto que no estorba, ``s`` por el recinto y ``s`` por azimut dan **la misma** excavación a ≤ 10⁻⁹ m.

Ninguna entrada se modifica: cada llamada da arrays nuevos de float64. Python puro (nivel 8), con numpy.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Generator, Iterator
from contextlib import closing

import numpy as np

from ..core.project.model import Progress
from ..gis.masks.compile import STEP_BUDGET_S
from . import grids
from .seeds import pace_progress

__all__ = ["NEIGHBORS", "geodesic", "geodesic_steps", "signed_distance", "signed_distance_edge_steps", "signed_distance_steps"]

NEIGHBORS = 16
"""Los vecinos por defecto de la distancia por el recinto (8 o 16; P-5: ver el módulo)."""
NODES_PER_UNIT = 1_000
"""Los nodos que se extraen de la cola antes de ceder el hilo: ``pace_progress`` agrupa estas unidades en pasos de ``budget_s``."""

_PAD = 2
"""El marco de celdas que rodea la rejilla (el mayor paso es de dos celdas): con él ningún índice sale de las listas."""
_STRAIGHT = ((0, 1), (1, 0), (0, -1), (-1, 0))
_DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
_KNIGHT = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))
_GEODESIC = "geodesic"
_SIGNED = "signed_distance"


def _headings(neighbors: int) -> tuple[tuple[int, int], ...]:
    if isinstance(neighbors, bool) or neighbors not in (8, 16):
        raise ValueError(f"la distancia por el recinto se mide con 8 o 16 vecinos, no con {neighbors!r}")
    return _STRAIGHT + _DIAGONAL + (_KNIGHT if neighbors == 16 else ())


def _between(d_row: int, d_col: int) -> tuple[tuple[int, int], ...]:
    """Las celdas, además de las dos de los extremos, que toca el segmento de un paso (con un pelo de ancho): ninguna en un paso
    recto, las dos de los lados en una diagonal y las dos que atraviesa uno «de caballo»."""
    if abs(d_row) + abs(d_col) == 1:
        return ()
    if abs(d_row) == 1 and abs(d_col) == 1:
        return ((d_row, 0), (0, d_col))
    if abs(d_col) == 2:
        return ((0, d_col // 2), (d_row, d_col // 2))
    return ((d_row // 2, 0), (d_row // 2, d_col))


def _side(value: float) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"el lado de la celda es positivo y finito, no {value!r}")
    return number


def _budget(value: float) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"el presupuesto de un paso (s) es positivo y finito, no {value!r}")
    return number


def _grid_mask(mask: object, what: str) -> np.ndarray:
    found = np.asarray(mask)
    if found.ndim != 2:
        raise ValueError(f"{what} es una rejilla de 2 dimensiones, no de {found.ndim}")
    return found.astype(bool, copy=False)


def _seed_cells(domain: np.ndarray, seeds: object) -> np.ndarray:
    """Las celdas de arranque ``(fila, columna)``, sin repetir y ordenadas (``int64``, ``(n, 2)``); rechaza las que faltan, las
    que no son celdas enteras de la rejilla y las que no son del dominio."""
    found = np.asarray(seeds)
    if found.dtype == np.bool_:
        if found.shape != domain.shape:
            raise ValueError(f"las semillas son una máscara de la forma del dominio {domain.shape}, no {found.shape}")
        cells = np.argwhere(found).astype(np.int64)
    else:
        if found.ndim != 2 or found.shape[1] != 2 or not np.issubdtype(found.dtype, np.integer):
            raise ValueError("las semillas son una máscara booleana de la forma del dominio o un array (n, 2) de celdas "
                             f"enteras (fila, columna), no {found.dtype} {found.shape}")
        cells = found.astype(np.int64)
    if cells.shape[0] == 0:
        raise ValueError("sin semillas: el frente necesita al menos una celda de arranque")
    rows, cols = domain.shape
    off = (cells[:, 0] < 0) | (cells[:, 0] >= rows) | (cells[:, 1] < 0) | (cells[:, 1] >= cols)
    if off.any():
        first = cells[int(np.argmax(off))]
        raise ValueError(f"la semilla ({int(first[0])}, {int(first[1])}) está fuera de la rejilla de {rows} × {cols} celdas")
    outside = ~domain[cells[:, 0], cells[:, 1]]
    if outside.any():
        first = cells[int(np.argmax(outside))]
        raise ValueError(f"hay {int(outside.sum())} semillas fuera del dominio del frente; la primera, la celda "
                         f"({int(first[0])}, {int(first[1])})")
    return np.unique(cells, axis=0)


# --- La distancia por el recinto -----------------------------------------------------------------------------------------------


def geodesic_steps(domain_mask: np.ndarray, seeds: np.ndarray, cell_m: float, *, neighbors: int = NEIGHBORS,
                   budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """La distancia (m) por el recinto desde ``seeds`` a cada celda de ``domain_mask`` (RF-022-10), por pasos de ``budget_s`` como
    mucho: el último ``Progress`` (fase ``geodesic``) lleva en ``result`` un array de float64 de la forma del dominio con la
    longitud del camino más corto que no sale del dominio (0 en las semillas) y NaN fuera del dominio o donde no llega.

    ``domain_mask`` es booleana de 2 dimensiones (el dominio del frente); ``seeds``, una máscara booleana de su forma o un
    array ``(n, 2)`` de celdas enteras ``(fila, columna)`` (un punto o una línea de arranque ya pasada a celdas); ``cell_m``, el
    lado de la celda (m); ``neighbors``, 8 o 16 (ver el módulo). ``ValueError`` **al llamar** si las entradas son
    incoherentes: una semilla fuera de la rejilla o **fuera del dominio** (con la celda), sin semillas, un lado, un
    presupuesto o una vecindad que no valen. Ninguna entrada se modifica; cerrar el generador a mitad no deja nada."""
    domain = _grid_mask(domain_mask, "el dominio")
    side = _side(cell_m)
    budget = _budget(budget_s)
    headings = _headings(neighbors)
    cells = _seed_cells(domain, seeds)
    work = _geodesic_units(domain, cells, side, headings)
    return pace_progress(work, budget, phase=_GEODESIC, running="Midiendo la distancia por el recinto…",
                         finished="Distancia por el recinto medida", total=max(2, domain.size // 40_000 + len(headings)))


def geodesic(domain_mask: np.ndarray, seeds: np.ndarray, cell_m: float, *, neighbors: int = NEIGHBORS) -> np.ndarray:
    """:func:`geodesic_steps` de una vez: el array de distancias (m). Mismos rechazos."""
    last: Progress | None = None
    for last in geodesic_steps(domain_mask, seeds, cell_m, neighbors=neighbors):
        pass
    if last is None or not isinstance(last.result, np.ndarray):  # inalcanzable: el último paso lo lleva
        raise RuntimeError("la distancia por el recinto no dio resultado")
    return last.result


def _geodesic_units(domain: np.ndarray, cells: np.ndarray, side: float, headings: tuple[tuple[int, int], ...]
                    ) -> Generator[None, None, np.ndarray]:
    """Las unidades de :func:`geodesic_steps`: las máscaras de paso de cada rumbo (una por unidad) y el Dijkstra, que cede el hilo
    cada :data:`NODES_PER_UNIT` nodos extraídos. Lo único que guarda son sus listas locales: cerrarlo no deja nada."""
    rows, cols = domain.shape
    width = cols + 2 * _PAD
    framed_shape = (rows + 2 * _PAD, width)
    frame = np.zeros(framed_shape, dtype=bool)
    frame[_PAD:-_PAD, _PAD:-_PAD] = domain
    yield
    table: list[tuple[bytes, int, float]] = []
    for d_row, d_col in headings:
        allowed = frame[_PAD:-_PAD, _PAD:-_PAD] & frame[_PAD + d_row:_PAD + d_row + rows, _PAD + d_col:_PAD + d_col + cols]
        for a_row, a_col in _between(d_row, d_col):
            allowed &= frame[_PAD + a_row:_PAD + a_row + rows, _PAD + a_col:_PAD + a_col + cols]
        framed = np.zeros(framed_shape, dtype=np.uint8)
        framed[_PAD:-_PAD, _PAD:-_PAD] = allowed
        table.append((framed.tobytes(), d_row * width + d_col, math.hypot(d_row, d_col) * side))
        yield
    inf = math.inf
    dist = [inf] * (framed_shape[0] * width)
    heap: list[tuple[float, int]] = []
    for row, col in cells.tolist():
        node = (row + _PAD) * width + col + _PAD
        dist[node] = 0.0
        heap.append((0.0, node))
    heapq.heapify(heap)
    pop, push = heapq.heappop, heapq.heappush
    yield
    while heap:
        count = 0
        while heap and count < NODES_PER_UNIT:
            reached, node = pop(heap)
            if reached > dist[node]:
                continue
            count += 1
            for permitted, offset, length in table:
                if permitted[node]:
                    other = node + offset
                    cost = reached + length
                    if cost < dist[other]:
                        dist[other] = cost
                        push(heap, (cost, other))
        yield
    found = np.array(dist, dtype=np.float64).reshape(framed_shape)[_PAD:-_PAD, _PAD:-_PAD].copy()
    yield
    found[~np.isfinite(found)] = np.nan
    return found


# --- La distancia con signo ----------------------------------------------------------------------------------------------------


def signed_distance_steps(inside_mask: np.ndarray, cell_m: float, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """La distancia con signo (m) de cada celda al contorno del área avanzada ``inside_mask`` (RF-022-14, H-10), por pasos de
    ``budget_s`` como mucho: el último ``Progress`` (fase ``signed_distance``) lleva en ``result`` un array de float64 de la
    forma de la máscara, positivo dentro del área y negativo fuera, a media celda de la distancia exacta al borde de la
    máscara (ver el módulo); ``+inf`` (``−inf``) en toda la rejilla si el área la ocupa entera (o no ocupa ninguna celda).

    ``inside_mask`` es booleana de 2 dimensiones; ``cell_m``, el lado de la celda (m). ``ValueError`` **al llamar** si la máscara
    no es de 2 dimensiones o el lado o el presupuesto no valen. Ninguna entrada se modifica; cerrar el generador a mitad no deja
    nada."""
    inside = _grid_mask(inside_mask, "el área avanzada")
    side = _side(cell_m)
    budget = _budget(budget_s)
    return _signed_steps(inside, side, budget)


def signed_distance(inside_mask: np.ndarray, cell_m: float) -> np.ndarray:
    """:func:`signed_distance_steps` de una vez: el array de distancias con signo (m). Mismos rechazos."""
    last: Progress | None = None
    for last in signed_distance_steps(inside_mask, cell_m):
        pass
    if last is None or not isinstance(last.result, np.ndarray):  # inalcanzable: el último paso lo lleva
        raise RuntimeError("la distancia con signo no dio resultado")
    return last.result


def signed_distance_edge_steps(inside_mask: np.ndarray, edge_values: np.ndarray, cell_m: float, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """:func:`signed_distance_steps` y, además, **el valor del borde** de cada celda (T58; RF-022-14): el de ``edge_values`` (de la forma de la máscara) en la celda de fuera más próxima, que es la que
    está pegada al borde del área que mide la distancia (la cota del terreno donde acaba el área avanzada, para saber a cuántos metros de la cresta sale la escalera del suelo). El último ``Progress``
    lleva en ``result`` la pareja ``(distancia, valor)``: la distancia, la de :func:`signed_distance_steps`; el valor, ``NaN`` en las celdas de fuera y en toda la rejilla si no hay contorno (el área la
    ocupa entera o ninguna celda). Solo se leen los valores de las celdas de fuera, que han de ser finitos (``ValueError`` al avanzar; la forma, al llamar). Ninguna entrada se modifica; cerrar el generador a
    mitad no deja nada."""
    inside = _grid_mask(inside_mask, "el área avanzada")
    values = np.asarray(edge_values, dtype=np.float64)
    if values.shape != inside.shape:
        raise ValueError(f"los valores del borde son una rejilla {values.shape}, no {inside.shape}")
    return _signed_steps(inside, _side(cell_m), _budget(budget_s), values)


def _signed_steps(inside: np.ndarray, side: float, budget_s: float, edge_values: np.ndarray | None = None) -> Iterator[Progress]:
    """Los pasos de :func:`signed_distance_steps` (y de :func:`signed_distance_edge_steps`, con ``edge_values``): los de las dos distancias al más próximo, tal cual, y el último con el resultado."""
    finished = "Distancia con signo medida"
    if not inside.any() or inside.all():
        flat = np.full(inside.shape, math.inf if inside.all() else -math.inf)
        yield Progress(_SIGNED, 1, 1, finished, result=flat if edge_values is None else (flat, np.full(inside.shape, np.nan)))
        return
    zeros = np.zeros(inside.shape, dtype=np.float64)
    nearest: list[grids.Nearest] = []
    done = 0
    for number, marked in enumerate((inside, ~inside)):  # la más próxima de dentro (para lo de fuera) y la más próxima de fuera (para lo de dentro)
        steps = grids.nearest_value_steps(marked, zeros if edge_values is None or number == 0 else edge_values, side, budget_s=budget_s)
        with closing(steps):
            for progress in steps:
                if isinstance(progress.result, grids.Nearest):
                    nearest.append(progress.result)
                else:
                    done += 1
                    yield Progress(_SIGNED, done, done + 8, "Midiendo la distancia con signo…")
    to_inside, to_outside = nearest
    found = np.empty(inside.shape, dtype=np.float64)
    found[inside] = (np.sqrt(to_outside.cells2[inside].astype(np.float64)) - 0.5) * side
    found[~inside] = -(np.sqrt(to_inside.cells2[~inside].astype(np.float64)) - 0.5) * side
    if edge_values is None:
        yield Progress(_SIGNED, done + 1, done + 1, finished, result=found)
        return
    edge = np.where(inside, to_outside.value, np.nan)
    yield Progress(_SIGNED, done + 1, done + 1, finished, result=(found, edge))
