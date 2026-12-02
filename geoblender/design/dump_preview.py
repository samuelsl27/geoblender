# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que dibuja la vista previa de los destinos del estéril en la Vista 3D (spec 031, T27; HU-031-1, HU-031-3; RF-031-21, RF-031-07, RF-031-08; plan 031 §5.5; UI-12, UI-31; ADR-0035; HT-2).

La función de dominio **pura** que arma, para ``bl.draw.dump``, lo que se ve antes de crear nada: perímetros, rayas y marcas en coordenadas **absolutas** float64 (el dibujo las pasa a locales respecto al
GeoOrigin antes del float32, ADR-0005). **No escribe nada** en el proyecto **ni calcula nada de minería**: lo que dibuja lo dejaron la preparación (:class:`~design.dump_model.DumpJob`: todo lo leído) y
«Calcular» (:class:`~design.dump_model.DumpOutcome`); aquí solo se reordena para el dibujo (como ``reserves.plan_preview`` a la 022). Lo del balance —por periodo, lo colocado y el déficit— lo reordena
:mod:`reserves.balance_preview`, que no importa nada de ``design`` (la lista cerrada ``reserves → design`` no se amplía).

- **Los perímetros** (:class:`PreviewDump`): cada destino con su **prioridad** (1 se rellena primero) y el ``rank`` que es su lugar en el orden de la prioridad —su **color**: el menor, el primero—, sus anillos
  abiertos, su área y un punto **de dentro** donde va su rótulo (la celda del perímetro más cercana a su centroide: en uno cóncavo el centro de su caja puede caer fuera).
- **Lo que quitan las restricciones** (:class:`PreviewLost`; RF-031-07, A5): cada zona de la 012 que toca el destino —las «sin relleno», los intocables y lo que queda fuera del relleno admitido, las mismas
  que mide el cálculo— con el **área de perímetro** que ocupa, sus **rayas** (una cada ``n`` filas de celdas, como mucho :data:`HATCH_LINES`, por tramos: nunca una raya que cruce el vacío entre dos zonas) y,
  **tras calcular**, la capacidad que quita (``alone_m3``, si fuera la única, y ``marginal_m3``, además de las demás: **no suman**, H-14); una zona que el cálculo no midió (el tope de zonas medidas) sale con su
  trama y su área y **sin** cifras: no se inventan.
- **Las depresiones creadas** (:class:`PreviewDepression`; RF-031-08): cada una en su lugar (la celda más baja) con su volumen, su área y su profundidad; con más de :data:`MAX_DEPRESSIONS` salen las mayores
  y ``depressions_total`` dice cuántas hay (la vista no se llena de marcas). **Un hallazgo: nada se corrige.**

**La caja** (:func:`extent`): la de todo lo que dibuja, en absolutas, para que la Vista 3D se acerque a ello al activarla (UI-12). Los datos son de solo lectura y sus arrays, float64 de solo lectura.
:func:`dumps_preview_steps` los saca **de uno en uno** (un paso por destino y por zona) para que quien los dibuja ceda el hilo; :func:`dumps_preview` los da de una vez. **Perezoso** (RNF-001-03): lo
importa ``bl.draw.dump`` al usarlo. Python puro con numpy (nivel 8); no importa ``reserves`` ni ``bl``.
"""

from __future__ import annotations

from collections.abc import Generator, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from ..gis.grid import Grid
from .dump_domain import DumpCells, dump_cells
from .dump_model import Depression, DumpJob, DumpOutcome, LostByZone
from .dump_surface import OUTSIDE_FILL_ZONE, UNTOUCHABLE_ZONE

__all__ = [
    "HATCH_LINES",
    "MAX_DEPRESSIONS",
    "MAX_HATCH_SEGMENTS",
    "DumpsPreview",
    "PreviewDepression",
    "PreviewDump",
    "PreviewLost",
    "dumps_preview",
    "dumps_preview_steps",
    "extent",
    "zone_name",
]

HATCH_LINES = 12
"""Las rayas como mucho de una zona (por sus filas; de dibujo, no un dato minero)."""
MAX_HATCH_SEGMENTS = 4000
"""Los tramos como mucho de las rayas de una zona (las muy fragmentadas, aclaradas; los de ``bl.draw.constraints.MAX_ZONE_SEGMENTS``)."""
MAX_DEPRESSIONS = 10
"""Las depresiones como mucho que se marcan (las que lista la ficha del destino, ``design.dump_store.MAX_LISTED_DEPRESSIONS``): las mayores."""

_SPECIAL_ZONES: Mapping[str, Mapping[str, str]] = {
    UNTOUCHABLE_ZONE: {"es": "Intocables", "en": "Untouchables"},
    OUTSIDE_FILL_ZONE: {"es": "Fuera del relleno admitido", "en": "Outside the admitted fill"},
}
"""Cómo se llaman, en cada idioma, las dos zonas que no son una restricción con nombre: la de todos los intocables y la de lo que queda fuera del relleno admitido (UI-08: nunca su clave)."""


# --- Los datos de lo que se dibuja ------------------------------------------------------------------------------------------------


def _frozen(points: object, width: int = 2) -> np.ndarray:
    """``points`` como array float64 ``(k, width)`` de solo lectura (copia)."""
    found = np.array(points, dtype=np.float64).reshape(-1, width)
    found.flags.writeable = False
    return found


def _open(ring: object) -> np.ndarray:
    """Un anillo ``(k, 2)`` abierto (sin repetir el primer vértice al final), float64 de solo lectura."""
    points = np.asarray(ring, dtype=np.float64)[:, :2]
    if len(points) > 3 and bool(np.array_equal(points[0], points[-1])):
        points = points[:-1]
    return _frozen(points)


@dataclass(frozen=True, slots=True, eq=False)
class PreviewDump:
    """Un destino: su ``code`` y su ``name`` (el de la persona), su ``kind`` (``exterior`` o ``hole``), su ``priority`` (1 se rellena primero), su ``rank`` (su lugar en el orden de la prioridad desde 0: su
    color), los ``rings`` de su perímetro (abiertos, absolutos), su ``area_m2`` (la de las celdas con el centro dentro, D-16) y el ``anchor`` de su rótulo (un punto de dentro)."""

    code: str
    name: str
    kind: str
    priority: int
    rank: int
    rings: tuple[np.ndarray, ...]
    area_m2: float
    anchor: tuple[float, float]


@dataclass(frozen=True, slots=True, eq=False)
class PreviewLost:
    """Lo que una zona le quita a un destino: el ``dump`` (su código) y su nombre (``dump_name``), la ``zone`` (su código) y su ``name`` (el de la persona; UI-08), el ``area_m2`` de perímetro que ocupa
    (0 si solo está en el derrame), las ``hatch`` (rayas ``(k, 2, 2)`` absolutas), el ``anchor`` de su rótulo y, **tras calcular**, la capacidad que quita (``alone_m3``: si fuera la única; ``marginal_m3``:
    además de las demás; ``None`` si no se midió). Las dos **no suman** entre zonas (H-14)."""

    dump: str
    dump_name: str
    zone: str
    name: str
    area_m2: float
    hatch: np.ndarray
    anchor: tuple[float, float]
    alone_m3: float | None = None
    marginal_m3: float | None = None


@dataclass(frozen=True, slots=True)
class PreviewDepression:
    """Una depresión cerrada que crea un destino (``dump``, su código, y su nombre ``dump_name``): su ``area_m2``, su ``volume_m3``, su ``depth_m`` y su ``place`` (la celda más baja, absoluta)."""

    dump: str
    dump_name: str
    area_m2: float
    volume_m3: float
    depth_m: float
    place: tuple[float, float]


@dataclass(frozen=True, slots=True, eq=False)
class DumpsPreview:
    """La vista previa de unos destinos: los ``dumps`` (por orden de prioridad), lo que quitan las restricciones (``lost``), las depresiones marcadas (``depressions``, las mayores) y cuántas hay
    (``depressions_total``), si se ha ``calculated`` (algún destino con su resultado) y el lado de la celda de la rejilla (``cell_m``: para el brazo de las marcas)."""

    dumps: tuple[PreviewDump, ...]
    lost: tuple[PreviewLost, ...]
    depressions: tuple[PreviewDepression, ...]
    depressions_total: int
    calculated: bool
    cell_m: float


# --- Lo que se lee ----------------------------------------------------------------------------------------------------------------


def zone_name(code: str, names: Mapping[str, str] | None = None, language: str = "es") -> str:
    """El nombre de la zona ``code`` para una persona (UI-08): el que dan ``names`` (el de la restricción de la 012); sin él, el de las dos zonas del cálculo (los intocables y lo que queda fuera del relleno
    admitido) en ``language`` y, sin ninguno, su código (el mismo que enseñan los hallazgos del destino); nunca una clave interna."""
    given = (names or {}).get(code)
    if given is not None and str(given).strip():
        return str(given)
    special = _SPECIAL_ZONES.get(code)
    if special is not None:
        return special.get(language, special["es"])
    return str(code)


def _hatch(mask: np.ndarray, grid: Grid) -> np.ndarray:
    """Las rayas de las celdas de ``mask`` (booleana de la ventana de ``grid``): una raya por tramo de cada fila elegida, a lo sumo :data:`HATCH_LINES` filas a intervalos iguales desde la más al norte
    (con menos filas que rayas, todas), por el centro de las celdas y de borde a borde de la primera y la última de cada tramo. Segmentos ``(k, 2, 2)`` absolutos float64; con más de
    :data:`MAX_HATCH_SEGMENTS` tramos, uno de cada ``n``."""
    rows = np.flatnonzero(mask.any(axis=1))
    if rows.size == 0:
        return np.empty((0, 2, 2), dtype=np.float64)
    stride = max(1, -(-int(rows.size) // HATCH_LINES))
    pieces: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for row in rows[::stride].tolist():
        padded = np.concatenate(([False], mask[row], [False]))
        edges = np.flatnonzero(padded[1:] != padded[:-1])
        y = float(grid.north - (row + 0.5) * grid.dy)
        for first, past in zip(edges[0::2].tolist(), edges[1::2].tolist(), strict=True):
            pieces.append(((float(grid.west + first * grid.dx), y), (float(grid.west + past * grid.dx), y)))
    found = np.array(pieces, dtype=np.float64).reshape(-1, 2, 2)
    if len(found) > MAX_HATCH_SEGMENTS:
        found = found[:: -(-len(found) // MAX_HATCH_SEGMENTS)]
    found = np.array(found)
    found.flags.writeable = False
    return found


def _nearest(mask: np.ndarray, grid: Grid) -> tuple[float, float]:
    """El centro (absoluto) de la celda de ``mask`` más cercana al centroide de sus celdas (la primera por filas si dos están igual de cerca): **siempre dentro** de ``mask``, aunque sea cóncava."""
    rows, cols = np.nonzero(mask)
    nearest = int(np.argmin((cols - cols.mean()) ** 2 + (rows - rows.mean()) ** 2))
    return (float(grid.west + (cols[nearest] + 0.5) * grid.dx), float(grid.north - (rows[nearest] + 0.5) * grid.dy))


def _restrictions(job: DumpJob, window: tuple[slice, slice]) -> list[tuple[str, np.ndarray]]:
    """Las restricciones del trabajo en su ventana, en el orden del cálculo (``dump_surface._restrictions``): las zonas (cada una con su código), los intocables y lo que queda fuera del relleno admitido."""
    found = [(zone.code, np.asarray(zone.mask[window])) for zone in job.zones]
    if bool(job.untouchable.any()):
        found.append((UNTOUCHABLE_ZONE, np.asarray(job.untouchable[window])))
    if not bool(job.fill_allowed.all()):
        found.append((OUTSIDE_FILL_ZONE, ~np.asarray(job.fill_allowed[window])))
    return found


def _lost_of(job: DumpJob, cells: DumpCells, data: np.ndarray, measured: Mapping[str, LostByZone], names: Mapping[str, str], language: str) -> Generator[None, None, list[PreviewLost]]:
    """Lo que quita cada restricción con celdas con dato en el perímetro o en su derrame: su área de perímetro, sus rayas y, si el cálculo la midió, lo que quita; un paso por zona."""
    found: list[PreviewLost] = []
    window = cells.window
    window_data = data[window]
    for code, mask in _restrictions(job, window):
        in_reach = mask & cells.reach & window_data
        if not bool(in_reach.any()):  # no toca el destino: no cambia nada (como en el cálculo)
            yield
            continue
        in_perimeter = mask & cells.perimeter & window_data
        shown = in_perimeter if bool(in_perimeter.any()) else in_reach
        area = float(np.count_nonzero(in_perimeter)) * float(cells.grid.cell_area)
        taken = measured.get(code)
        found.append(PreviewLost(job.spec.code, job.spec.name, code, zone_name(code, names, language), area, _hatch(shown, cells.grid), _nearest(shown, cells.grid),
                                 None if taken is None else taken.alone_m3, None if taken is None else taken.marginal_m3))
        yield
    return found


def _depression(job: DumpJob, item: Depression) -> PreviewDepression:
    return PreviewDepression(job.spec.code, job.spec.name, float(item.area_m2), float(item.volume_m3), float(item.depth_m), (float(item.place[0]), float(item.place[1])))


def dumps_preview_steps(jobs: Sequence[DumpJob], outcomes: Mapping[str, DumpOutcome] | None = None, *, zone_names: Mapping[str, str] | None = None,
                        language: str = "es") -> Generator[None, None, DumpsPreview]:
    """Los pasos de :func:`dumps_preview`: uno por destino y uno por restricción; el resultado es el ``StopIteration.value``. Cerrarlo a mitad no deja nada (no escribe ni guarda nada). ``ValueError`` si un
    destino se repite (un error del programa)."""
    items = tuple(jobs)
    codes = [job.spec.code for job in items]
    if len(set(codes)) != len(codes):
        raise ValueError(f"un destino se previsualiza una sola vez, no dos: {sorted(code for code in set(codes) if codes.count(code) > 1)}")
    done = dict(outcomes or {})
    names = dict(zone_names or {})
    ordered = sorted(items, key=lambda job: (job.spec.priority, job.spec.code))
    shown: list[PreviewDump] = []
    lost: list[PreviewLost] = []
    depressions: list[PreviewDepression] = []
    cell = 0.0
    for rank, job in enumerate(ordered):
        data = np.isfinite(job.support)
        cells = dump_cells(job.perimeters, job.grid, spill_m=job.spec.spill_m, fill_allowed=np.ones(job.grid.shape, dtype=bool), data=data)
        cell = max(cell, float(job.grid.dx), float(job.grid.dy))
        rings = tuple(_open(ring) for polygon in job.perimeters for ring in polygon)
        shown.append(PreviewDump(job.spec.code, job.spec.name, str(job.spec.kind), int(job.spec.priority), rank, rings, float(cells.perimeter_area_m2), _nearest(cells.perimeter, cells.grid)))
        yield
        outcome = done.get(job.spec.code)
        measured = {} if outcome is None else {item.zone: item for item in outcome.lost}
        lost.extend((yield from _lost_of(job, cells, data, measured, names, language)))
        if outcome is not None:
            depressions.extend(_depression(job, item) for item in outcome.depressions)
        yield
    depressions.sort(key=lambda item: (-item.volume_m3, item.dump, item.place))
    calculated = any(job.spec.code in done for job in items)
    return DumpsPreview(tuple(shown), tuple(lost), tuple(depressions[:MAX_DEPRESSIONS]), len(depressions), calculated, cell)


def dumps_preview(jobs: Sequence[DumpJob], outcomes: Mapping[str, DumpOutcome] | None = None, *, zone_names: Mapping[str, str] | None = None, language: str = "es") -> DumpsPreview:
    """La vista previa de los destinos ``jobs`` (:class:`~design.dump_model.DumpJob`: lo que lee «Escombrera por tongadas…» o lo que lee el balance) y, si ya se calcularon, de ``outcomes`` (su
    :class:`~design.dump_model.DumpOutcome` por código de destino): :func:`dumps_preview_steps` de una vez. Solo lee."""
    work = dumps_preview_steps(jobs, outcomes, zone_names=zone_names, language=language)
    while True:
        try:
            next(work)
        except StopIteration as finished:
            found: DumpsPreview = finished.value
            return found


# --- La caja ----------------------------------------------------------------------------------------------------------------------


def extent(found: DumpsPreview) -> tuple[float, float, float, float] | None:
    """La caja ``(xmin, ymin, xmax, ymax)`` **absoluta** (float64) de todo lo que dibuja la vista previa ``found`` (UI-12: la Vista 3D se acerca a ella al activarla): los perímetros, las rayas de lo que
    quitan las restricciones (siempre dentro del perímetro o de su derrame) y las marcas de las depresiones. ``None`` si no hay nada que dibujar."""
    groups: list[np.ndarray] = [ring for dump in found.dumps for ring in dump.rings]
    groups += [item.hatch.reshape(-1, 2) for item in found.lost]
    groups += [np.array([item.place], dtype=np.float64) for item in found.depressions]
    points = [np.asarray(group, dtype=np.float64).reshape(-1, 2) for group in groups if len(group)]
    if not points:
        return None
    every = np.concatenate(points)
    return (float(every[:, 0].min()), float(every[:, 1].min()), float(every[:, 0].max()), float(every[:, 1].max()))
