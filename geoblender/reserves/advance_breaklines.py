# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura del MDT de un avance (spec 028, T24; HU-028-3; RF-028-16, RF-028-17; plan 028 §5.1 y §5.4 A9; D-16; ADR-0034).

El MDT de un avance (``res_mdt_<plan>_<periodo>``, RF-022-15) es una superficie de la versión, pero nadie lo escalonó: **sus roturas son las del
escalonado registrado de la superficie de la que sale su frente, recortadas con el área avanzada** (D-16). Lo que se hereda y de dónde lo dice lo
guardado con su procedencia (:func:`advance_trace`, :class:`AdvanceTrace`):

- **la superficie de la que sale cada frente**: la entrada ``final_<frente>`` (``reserves.provenance.advance_final_role``) de la operación que
  escribió el MDT (``res.advances``), la superficie final o de explotación de su corta o su cantera;
- **el área avanzada** del frente en ese periodo: los anillos de su fila en la capa de contornos que escribió la misma operación (``res_pad_``,
  ``reserves.advance_layer``: lo excavado desde la partida hasta el fin del periodo, acumulado).

Las roturas de cada frente (:func:`advance_breaklines`) son las de ``design.breaklines`` de su superficie —``compute_breaklines`` con los
ajustes de su **escalonado propio** (``own_benching_settings``: las cortas cuya superficie es ella, las bermas de su rejilla o de su
cantera al vuelo, con sus rampas, y las pistas de la versión) y los umbrales de D-5 de la versión (``filters_in``, T20)— recortadas con su área
(:func:`clip_breaklines`: dentro, con su tipo, su cota, su altura, su banco y su pendiente, los vértices de dentro bit a bit y uno en cada
cruce con el borde; fuera, nada). Un frente cuya superficie no tiene escalonado propio, o que no se sabe de qué superficie sale, no da roturas
y se cuenta (``advance_without_benching``); si no hay **ninguno** trazable, se rechaza (RF-028-17, ``res.advance_breaklines_no_benching``:
dice de qué superficies salen sus frentes y cuáles de la versión tienen escalonado) y quedan las curvas y los bordes, que se piden aparte.

**No se guarda** (decisión de la T24, revisable): es una cuenta sobre datos que ya están guardados con su procedencia (el MDT, ``res_pad_`` y
las fuentes de la superficie de partida); ``design`` no sabe nada de los avances (no importa ``reserves``) y ``reserves`` solo importa de
``design.breaklines`` (la lista cerrada de ``test_reserves_design_imports``). Solo lee. Python puro con numpy (nivel 9).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

from ..core.datasets import registry as dataset_registry
from ..core.versions.model import Version
from ..design.breaklines import Breakline, BreaklineFilters, Breaklines, benched_surfaces, compute_breaklines, filters_in, own_benching_settings, pit_surfaces
from ..gis.store import StoreProject
from . import provenance as declared
from .advance_layer import read_contour_layer
from .messages import ResError

__all__ = ["UNTRACED", "AdvanceFront", "AdvanceTrace", "advance_breaklines", "advance_trace", "clip_breaklines"]

UNTRACED = "advance_without_benching"
"""El motivo con que se cuenta un frente sin herencia trazable (``design.breaklines.DISCARD_REASONS``)."""
_IO = "SELECT direction, role, item_uid FROM gb_operation_io WHERE operation_uid = ? AND item_kind = 'dataset' ORDER BY fid"
_FINAL = declared.advance_final_role("")
_CELLS = 2_000_000
"""Cuántos pares (punto o tramo, arista) se comparan de una vez."""


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceFront:
    """Un frente con área avanzada en el periodo: su código (``front``), la superficie de la que sale (``surface``, el nombre de su dato;
    ``None`` si no se sabe) y los anillos cerrados ``(k, 2)`` de su área (``rings``, float64 absolutos; par-impar)."""

    front: str
    surface: str | None
    rings: tuple[np.ndarray, ...]


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceTrace:
    """De dónde salen las roturas del MDT ``mdt``: su plan y su periodo (códigos), la operación que lo escribió, la capa de contornos (el
    nombre de su dato) y cada frente con área en el periodo, en el orden de la capa."""

    mdt: str
    plan: str
    period: str
    operation_uid: str
    contours: str
    fronts: tuple[AdvanceFront, ...]


# --- El recorte ----------------------------------------------------------------------------------------------------------------------------


def _checked_rings(rings: Sequence[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Las aristas ``(A, B)`` de los anillos (``(k, 2)`` o ``(k, 3)``, cerrados o no). ``ValueError`` si uno no tiene tres vértices distintos."""
    starts: list[np.ndarray] = []
    ends: list[np.ndarray] = []
    for ring in rings:
        xy = np.asarray(ring, dtype=np.float64)
        if xy.ndim != 2 or xy.shape[1] < 2:
            raise ValueError("un anillo del área avanzada es (k, 2) o (k, 3)")
        xy = xy[:, :2]
        if not np.isfinite(xy).all() or len(np.unique(xy, axis=0)) < 3:
            raise ValueError("un anillo del área avanzada tiene al menos tres vértices distintos y finitos")
        if not np.array_equal(xy[0], xy[-1]):
            xy = np.vstack([xy, xy[:1]])
        starts.append(xy[:-1])
        ends.append(xy[1:])
    if not starts:
        return np.empty((0, 2)), np.empty((0, 2))
    return np.concatenate(starts), np.concatenate(ends)


def _inside(points: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Par-impar: si cada punto ``(m, 2)`` queda dentro de las aristas ``a`` → ``b``."""
    found = np.zeros(len(points), dtype=bool)
    if not len(a):
        return found
    step = max(1, _CELLS // len(a))
    for top in range(0, len(points), step):
        px = points[top:top + step, 0:1]
        py = points[top:top + step, 1:2]
        straddle = (a[None, :, 1] > py) != (b[None, :, 1] > py)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = a[None, :, 0] + (py - a[None, :, 1]) * (b[None, :, 0] - a[None, :, 0]) / (b[None, :, 1] - a[None, :, 1])
        found[top:top + step] = (np.count_nonzero(straddle & (px < at), axis=1) % 2) == 1
    return found


def _crossings(p0: np.ndarray, p1: np.ndarray, a: np.ndarray, b: np.ndarray) -> list[np.ndarray]:
    """Para cada tramo ``p0[i]`` → ``p1[i]``, los parámetros ``t`` en (0; 1), ordenados y sin repetir, donde cruza una arista ``a`` → ``b``."""
    found: list[np.ndarray] = [np.empty(0)] * len(p0)
    if not len(a):
        return found
    q = b - a
    step = max(1, _CELLS // len(a))
    for top in range(0, len(p0), step):
        start = p0[top:top + step]
        r = p1[top:top + step] - start
        wx = a[None, :, 0] - start[:, 0:1]
        wy = a[None, :, 1] - start[:, 1:2]
        denom = r[:, 0:1] * q[None, :, 1] - r[:, 1:2] * q[None, :, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (wx * q[None, :, 1] - wy * q[None, :, 0]) / denom
            u = (wx * r[:, 1:2] - wy * r[:, 0:1]) / denom
        hit = (denom != 0.0) & (t > 0.0) & (t < 1.0) & (u >= 0.0) & (u <= 1.0)
        for row in np.flatnonzero(hit.any(axis=1)):
            found[top + int(row)] = np.unique(t[row][hit[row]])
    return found


def _pieces(line: Breakline, a: np.ndarray, b: np.ndarray) -> list[np.ndarray] | None:
    """Los trozos de ``line`` dentro de las aristas (``None``: entera dentro)."""
    xyz = line.xyz
    ts = _crossings(xyz[:-1, :2], xyz[1:, :2], a, b)
    nodes: list[np.ndarray] = []
    for index, crossing in enumerate(ts):
        nodes.append(xyz[index])
        if len(crossing):
            nodes.extend(xyz[index] + t * (xyz[index + 1] - xyz[index]) for t in crossing)
    nodes.append(xyz[-1])
    points = np.array(nodes, dtype=np.float64)
    inside = _inside(0.5 * (points[:-1, :2] + points[1:, :2]), a, b)
    if inside.all() and len(points) == len(xyz):
        return None
    runs: list[tuple[int, int]] = []  # sub-tramos [primero, último]
    start: int | None = None
    for index, flag in enumerate(inside):
        if flag and start is None:
            start = index
        elif not flag and start is not None:
            runs.append((start, index - 1))
            start = None
    if start is not None:
        runs.append((start, len(inside) - 1))
    pieces = [points[first:last + 2] for first, last in runs]
    closed = bool(np.array_equal(xyz[0], xyz[-1]))
    if closed and len(runs) > 1 and runs[0][0] == 0 and runs[-1][1] == len(inside) - 1:
        pieces = [np.vstack([pieces[-1], pieces[0][1:]]), *pieces[1:-1]]
    return [piece for piece in pieces if len(np.unique(piece[:, :2], axis=0)) >= 2]


def clip_breaklines(found: Breaklines, rings: Sequence[np.ndarray]) -> Breaklines:
    """Las roturas ``found`` recortadas con el área de los anillos ``rings`` (par-impar: un anillo dentro de otro es un hueco): de cada una, lo
    que queda dentro, con su tipo, su cota, su altura de banco, su banco y su pendiente (la longitud, la de lo que queda), los vértices de dentro
    **bit a bit** y un vértice en cada cruce con el borde (sobre su tramo; en una de cota fija, a su cota exacta); una entera dentro sale tal
    cual y una entera fuera no sale. Un anillo cerrado que entra y sale da polilíneas abiertas que empiezan y acaban en el borde. Lo descartado
    de ``found`` sigue contado. ``ValueError`` si un anillo no tiene tres vértices distintos."""
    a, b = _checked_rings(rings)
    kept: list[Breakline] = []
    for line in found.lines:
        pieces = _pieces(line, a, b)
        if pieces is None:
            kept.append(line)
            continue
        kept.extend(Breakline(piece, line.kind, line.level_m, line.bench_height_m, line.bench, None, line.gradient_pct) for piece in pieces)
    return Breaklines(tuple(kept), found.discarded)


# --- La herencia ---------------------------------------------------------------------------------------------------------------------------


def advance_trace(project: StoreProject, version: Version, mdt: str) -> AdvanceTrace:
    """De dónde salen las roturas del MDT de un avance ``mdt`` (el nombre o el uid de su dato ``res_mdt_<plan>_<periodo>``, vivo en la versión
    ``version``): la operación que lo escribió, su capa de contornos (``res_pad_<plan>``, su salida), el periodo y, de cada frente con fila en
    ese periodo, la superficie de la que sale (su entrada ``final_<frente>``; ``None`` si no la tiene o ya no está) y los anillos de su área.
    ``ValueError`` si ``mdt`` no es el MDT vivo de un avance de la versión. Solo lee."""
    prefix = declared.FAMILIES_BY_CODE[declared.ADVANCE_SURFACE].prefix
    contours_prefix = declared.FAMILIES_BY_CODE[declared.ADVANCE_CONTOURS].prefix
    with project.read() as conn:
        record = dataset_registry.get(conn, mdt, version_uid=version.uid)
        mine = record is not None and conn.execute("SELECT 1 FROM gb_dataset WHERE uid = ? AND version_uid = ?", (record.uid, version.uid)).fetchone() is not None
        if record is None or not mine or not record.live or not record.name.startswith(prefix):
            raise ValueError(f"«{mdt}» no es el MDT vigente de un avance de {version.code}")
        finals: dict[str, str | None] = {}
        contours = []
        for direction, role, uid in conn.execute(_IO, (record.operation_uid,)).fetchall():
            if direction == "in" and str(role).startswith(_FINAL) and len(str(role)) > len(_FINAL):
                used = dataset_registry.get(conn, str(uid))
                finals[str(role)[len(_FINAL):]] = None if used is None else used.name
            elif direction == "out" and role == declared.ADVANCE_CONTOURS_ROLE:
                contours.append(dataset_registry.get(conn, str(uid)))
        if len(contours) != 1 or contours[0] is None or not contours[0].name.startswith(contours_prefix):
            raise ValueError(f"la operación que escribió «{record.name}» no escribió una capa de contornos de avances")
        layer = contours[0]
        plan = layer.name[len(contours_prefix):]
        if not record.name.startswith(f"{prefix}{plan}_"):
            raise ValueError(f"«{record.name}» no es un MDT del plan de «{layer.name}»")
        period = record.name[len(prefix) + len(plan) + 1:]
        rows = read_contour_layer(conn, layer.locator)
    fronts: dict[str, list[np.ndarray]] = {}
    for row in rows:
        if row.period == period:
            fronts.setdefault(row.front, []).extend(row.lines)
    return AdvanceTrace(record.name, plan, period, record.operation_uid, layer.name,
                        tuple(AdvanceFront(front, finals.get(front), tuple(rings)) for front, rings in fronts.items()))


def advance_breaklines(project: StoreProject, version: Version, mdt: str, *, filters: BreaklineFilters | None = None) -> Breaklines:
    """Las roturas del MDT de un avance ``mdt`` en la versión ``version`` (D-16; véase el módulo): las de la superficie de la que sale cada
    frente (su escalonado propio, filtradas con ``filters``; sin ellos, los umbrales de la versión) recortadas con su área avanzada; un frente
    sin herencia trazable se cuenta (:data:`UNTRACED`). Un periodo sin área avanzada no da ninguna. Rechazos: ``ValueError`` si ``mdt`` no es
    el MDT de un avance (:func:`advance_trace`) y ``res.advance_breaklines_no_benching`` si ningún frente con área tiene herencia trazable
    (RF-028-17). Solo lee."""
    trace = advance_trace(project, version, mdt)
    used = filters_in(project, version) if filters is None else filters
    found = Breaklines()
    computed: dict[str, Breaklines] = {}
    traced = 0
    for front in trace.fronts:
        settings = None if front.surface is None else own_benching_settings(project, version, front.surface)
        if settings is None or front.surface is None:
            found = found + Breaklines((), MappingProxyType({UNTRACED: 1}))
            continue
        traced += 1
        if front.surface in computed:
            source = Breaklines(computed[front.surface].lines)  # lo descartado de una superficie, una vez
        else:
            source = computed[front.surface] = compute_breaklines(project, version, settings, filters=used)
        found = found + clip_breaklines(source, front.rings)
    if trace.fronts and not traced:
        surfaces = ", ".join(dict.fromkeys(front.surface for front in trace.fronts if front.surface is not None)) or "—"
        others = list(dict.fromkeys([*pit_surfaces(project, version).values(), *benched_surfaces(project, version)]))
        shown = {"names": ", ".join(others), "names_en": ", ".join(others)} if others else {"names": "ninguna", "names_en": "none"}
        raise ResError("res.advance_breaklines_no_benching", obj=f"Líneas de rotura «{trace.mdt}»", field="superficie", value=trace.mdt,
                       version=version.code, surfaces=surfaces, **shown)
    return found
