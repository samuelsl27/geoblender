# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que dibuja la vista previa del balance de tierras en la leyenda de la Vista 3D (spec 031, T27; HU-031-3; RF-031-21, RF-031-15, RF-031-16, RF-031-10; plan 031 §5.5; UI-12, UI-31; ADR-0035; HT-2).

La función de dominio **pura** que reordena, para ``bl.draw.dump``, la :class:`~reserves.balance_model.BalanceTable` de un plan (la que deja ``reserves.balance_place.balance`` al calcular y que «Calcular» enseña
**sin escribir**): por periodo, **lo colocado y el déficit** (el que suma el periodo, ``added_m3``, y el acumulado, ``deficit_m3``: lo que no cupo hasta él), si cabe, el K máximo admisible hasta él y, por destino,
lo colocado hasta el último periodo con su capacidad y lo que le queda. **No calcula nada de minería** (todo lo dejó el balance) **ni importa nada de** ``design``: la lista cerrada ``reserves → design`` no se
amplía (``tests/unit/architecture/test_dump_architecture_031.py``). Los destinos con su perímetro los dibuja :mod:`design.dump_preview`; ``bl.draw.dump`` junta las dos por el código del destino.

**Sin K** de una unidad con volumen (RF-031-10) la tabla sale sin déficit ni K máximo (``None``) y sin nada colocado: aquí se conserva tal cual (``fits`` ``None``, ``complete`` falso); **nunca se supone un
K ni se dibuja un 0 que parezca un balance que cabe**. Python puro (nivel 10). **Perezoso**: lo importa ``bl.draw.dump`` al usarlo, no ``bl`` al registrarse.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .balance_model import BalanceTable

__all__ = ["BalancePreview", "PreviewDumpTotal", "PreviewPeriodRow", "balance_preview", "fits"]

TOLERANCE = 1e-9
"""La tolerancia relativa (a lo que había que colocar) bajo la cual un arrastre es el resto de una suma de coma flotante y no un déficit (como ``reserves.balance_model``)."""


def fits(deficit_m3: float, scale_m3: float = 1.0) -> bool:
    """Si un déficit de ``deficit_m3`` m³ es nulo para quien lo dibuja: no pasa de :data:`TOLERANCE` veces ``scale_m3`` (lo que había que colocar; al menos 1 m³). Un resto de coma flotante no es un déficit."""
    return float(deficit_m3) <= TOLERANCE * max(1.0, abs(float(scale_m3)))


@dataclass(frozen=True, slots=True)
class PreviewPeriodRow:
    """Un periodo: su código y su ``name`` (el de la persona), lo ``placed_m3`` en los destinos, el déficit que **suma** el periodo (``added_m3``) y el **acumulado** hasta él (``deficit_m3``: lo que no cupo; ``None``
    si falta algún K), el K máximo admisible hasta el periodo (``kmax``; ``None`` sin K) y si cabe (``fits``: ``None`` si falta algún K)."""

    period: str
    name: str
    placed_m3: float
    added_m3: float | None
    deficit_m3: float | None
    kmax: float | None
    fits: bool | None


@dataclass(frozen=True, slots=True)
class PreviewDumpTotal:
    """Lo colocado en un destino hasta el último periodo: su código y su ``name``, su ``priority`` (1 se rellena primero), su capacidad (``capacity_m3``: la del último periodo en que está abierto), lo
    ``placed_m3`` acumulado y lo que le queda (``free_m3``)."""

    dump: str
    name: str
    priority: int
    capacity_m3: float
    placed_m3: float
    free_m3: float


@dataclass(frozen=True, slots=True)
class BalancePreview:
    """La vista previa de un balance: su ``name``, sus ``periods`` en el orden del plan, los totales por ``dumps`` (por prioridad; vacíos sin K), si ``complete`` (todos los periodos con K) y el primer periodo en
    que no cabe (``first_deficit``: su código; ``""`` si cabe o no se sabe)."""

    name: str
    periods: tuple[PreviewPeriodRow, ...]
    dumps: tuple[PreviewDumpTotal, ...]
    complete: bool
    first_deficit: str

    def total(self, dump: str) -> PreviewDumpTotal:
        """Lo colocado en el destino ``dump``; :class:`KeyError` si el balance no lo coloca."""
        for item in self.dumps:
            if item.dump == dump:
                return item
        raise KeyError(f"el balance no coloca nada en «{dump}»")


def balance_preview(table: BalanceTable, *, period_names: Mapping[str, str] | None = None, dump_names: Mapping[str, str] | None = None, name: str = "") -> BalancePreview:
    """La vista previa de la tabla del balance ``table``: por periodo (fila del periodo y acumulada hasta él) lo colocado, el déficit, si cabe y el K máximo; por destino, lo colocado hasta el final.
    ``period_names`` y ``dump_names``: el nombre de cada periodo y de cada destino por su código (sin él, el código: el que dio la persona al periodo; UI-08); ``name``: el del balance. Solo lee;
    :class:`TypeError` si ``table`` no es una ``BalanceTable`` (un error del programa)."""
    if not isinstance(table, BalanceTable):
        raise TypeError(f"la vista previa del balance sale de una BalanceTable, no de {table!r}")
    periods_named = dict(period_names or {})
    dumps_named = dict(dump_names or {})
    rows: list[PreviewPeriodRow] = []
    for single in (item for item in table.rows if not item.cumulative):
        until = table.row(single.period, cumulative=True)
        deficit = until.deficit_m3
        rows.append(PreviewPeriodRow(single.period, periods_named.get(single.period, single.period), single.placed_m3, single.deficit_m3, deficit, single.kmax,
                                     None if deficit is None else fits(deficit, until.placed_m3 + deficit)))
    last: dict[str, int] = {}
    for index, item in enumerate(table.placements):
        last[item.dump] = index
    totals = [table.placements[index] for index in last.values()]
    shown = tuple(PreviewDumpTotal(item.dump, dumps_named.get(item.dump, item.dump), item.priority, item.capacity_m3, item.cumulative_m3, item.free_after_m3)
                  for item in sorted(totals, key=lambda found: (found.priority, found.dump)))
    complete = bool(rows) and all(item.deficit_m3 is not None for item in rows)
    first = next((item.period for item in rows if item.fits is False), "")
    return BalancePreview(name, tuple(rows), shown, complete, first)
