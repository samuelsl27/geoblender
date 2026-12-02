# SPDX-License-Identifier: GPL-3.0-or-later
"""La accesibilidad de las pistas de los avances, leída del proyecto para las comprobaciones (spec 022, T51; HU-022-4; RF-022-21, RF-022-17; plan 022 §5.4 A13; ADR-0034; verificación única, hallazgo A-1).

Las comprobaciones de la accesibilidad (``design.advance_check``: los bancos sin berma comunicada y las curvas de revuelta sobre relleno) necesitan, **de cada avance**, lo que no es de la 022: las pistas
que se grabaron sobre su MDT (la 017, RF-022-17) y la accesibilidad que se calculó sobre «el MDT con pistas». Este módulo lo **lee** del proyecto, **por su papel y sin escribir nada**, y lo deja en la
:class:`~reserves.advance_store.PreparedAdvances` (:attr:`~reserves.advance_store.PreparedAdvances.access`) para que :func:`reserves.advance_run.advance_calculate_steps` lo pase a ``check_steps`` y a
``turn_curves_steps``:

- **El MDT con pistas** de cada periodo (:func:`reserves.advance_recompute.advance_tail`): la última superficie de la cadena de entidades que parte de su ``res_mdt_<plan>_<k>``. **Sin pistas es el propio
  MDT y no hay nada que comprobar** (RF-022-21: «cuando haya pistas en el MDT»).
- **Las pistas** (``design.access_store.roads_from``: las pistas al día cuya cadena parte de ese MDT, con su eje por estaciones y el medio ancho de su calzada) en grupos de **un mismo medio ancho** (una
  comprobación de curvas por grupo: la sección de cada pista es la suya).
- **Lo alcanzable** (``design.access_store.accessibilities_on``: las accesibilidades **al día** hechas sobre el MDT con pistas, su rejilla ``des_acc_`` de 1 alcanzable y 0 no); con varias, **la unión** (como la
  verificación de la 012: una zona está comunicada si alguna la comunica). Una rejilla de otra forma, CRS o datum que la de los avances **no se usa** (no se remuestrea ni se supone).
- **Sin pistas, sin accesibilidad al día o con la rejilla de otra forma, el periodo no tiene accesibilidad** (no hay hallazgos de este tipo en él): lo que no se puede comprobar no se inventa.

**No es una entrada de ``res.advances``** (ni se guarda ni se reproduce): las pistas se apoyan en el MDT que la operación escribe y la accesibilidad en las pistas, así que si el avance las consumiera,
recalcular el avance dejaría obsoletas las pistas y estas dejarían obsoleto el avance, sin fin. Lo lee, por eso, quien calcula **con proyecto** («Calcular» y el recálculo), y los hallazgos que salen
(:data:`~reserves.advance_create.ACCESS_FINDINGS`) enseñan en el cálculo pero **no se escriben** en ``res_afn_``: la reproducción congelada, que no tiene el proyecto, da lo mismo que antes.

Cada paso de la lectura es una banda de filas o una consulta corta (≤ 0,05 s). Python puro con numpy (nivel 10); de ``design`` solo importa ``access_store`` (la lista cerrada de la prueba de
arquitectura).
"""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
from typing import Any

import numpy as np

from ..design import access_store
from ..gis.messages import GisError
from ..gis.store import StoreProject
from . import provenance as declared
from .advance_recompute import advance_tail
from .advance_store import PreparedAdvances
from .messages import ResError
from .plan_model import AdvanceAccess, PeriodAccess, RoadGroup
from .surfaces import BAND_ROWS, SurfaceRef, band_reader, check_pair, surface_source
from .volumes import START

__all__ = ["attach_access", "attach_access_units", "read_access_units"]


def _read_reachable(project: StoreProject, prepared: PreparedAdvances, name: str) -> Generator[None, None, np.ndarray | None]:
    """La rejilla de lo alcanzable ``name`` (``des_acc_``) como máscara booleana de la rejilla de los avances (una banda por unidad de trabajo), o ``None`` si no es de esa rejilla, CRS o datum o no se
    puede leer como una superficie (no se remuestrea: lo que no casa no se usa)."""
    grid = prepared.job.grid
    try:
        source = surface_source(project, SurfaceRef(dataset=name, label=name), version_uid=prepared.version.uid)
        check_pair(prepared.sources[START], source)
    except (ResError, GisError):
        return None
    mask = np.zeros(grid.shape, dtype=bool)
    reader = band_reader(source, grid, rows=BAND_ROWS)
    try:
        for top, band in reader:
            part = np.asarray(band, dtype=np.float64)
            mask[top:top + BAND_ROWS] = np.nan_to_num(part, nan=0.0) > 0.5
            yield
    finally:
        reader.close()
    return mask


def read_access_units(project: StoreProject, prepared: PreparedAdvances) -> Generator[None, None, AdvanceAccess | None]:
    """Las unidades (cada ``yield``, una; ≤ 0,05 s: una consulta o una banda) de leer la accesibilidad de las pistas de cada periodo de ``prepared`` (véase el módulo); lo que devuelve es el
    :class:`~reserves.plan_model.AdvanceAccess` —con un :class:`~reserves.plan_model.PeriodAccess` por cada periodo que tiene pistas **y** una accesibilidad al día— o ``None`` si ninguno la tiene.
    **Solo lee**: nada se escribe en el proyecto."""
    plan, version = prepared.plan, prepared.version
    found: list[PeriodAccess] = []
    for period in plan.periods:
        yield
        mdt = declared.dataset_name(declared.ADVANCE_SURFACE, f"{plan.code}_{period.code}")
        tail = advance_tail(project, version.uid, plan.code, period.code)
        if tail == mdt:  # sin pistas: no hay nada que comunicar ni curvas
            continue
        yield
        roads = access_store.roads_from(project, version.uid, mdt)
        accessibilities = access_store.accessibilities_on(project, version.uid, tail) if roads else ()
        reachable: np.ndarray | None = None
        used: list[str] = []
        for item in accessibilities:
            part = yield from _read_reachable(project, prepared, item.reachable.name)
            if part is None:
                continue
            reachable = part if reachable is None else np.logical_or(reachable, part)
            used.append(item.code)
        if reachable is None:
            continue
        halves = sorted({item.half_width_m for item in roads})
        groups = tuple(RoadGroup(half, tuple((item.x, item.y, item.radius_m) for item in roads if item.half_width_m == half), tuple(item.code for item in roads if item.half_width_m == half))
                       for half in halves)
        found.append(PeriodAccess(period.code, tail, reachable, groups, tuple(used)))
    return AdvanceAccess(tuple(found)) if found else None


def attach_access_units(project: StoreProject, prepared: PreparedAdvances) -> Generator[None, None, PreparedAdvances]:
    """:func:`read_access_units` con su resultado puesto en una copia de ``prepared`` (:attr:`~reserves.advance_store.PreparedAdvances.access`); el valor que devuelve es la
    :class:`~reserves.advance_store.PreparedAdvances` completa. Lo demás de lo preparado (los hashes, lo visto, los parámetros) no cambia: la accesibilidad no es una entrada de la operación."""
    access = yield from read_access_units(project, prepared)
    return replace(prepared, access=access)


def attach_access(project: StoreProject, prepared: PreparedAdvances) -> PreparedAdvances:
    """:func:`attach_access_units` de una vez (sin ceder el hilo): la :class:`~reserves.advance_store.PreparedAdvances` con la accesibilidad de sus pistas."""
    work: Any = attach_access_units(project, prepared)
    while True:
        try:
            next(work)
        except StopIteration as stop:
            result: PreparedAdvances = stop.value
            return result
