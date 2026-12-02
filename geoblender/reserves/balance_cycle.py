# SPDX-License-Identifier: GPL-3.0-or-later
"""Cuándo la curva de un destino, obsoleta **solo por su propio ciclo**, vale para recalcular el balance (spec 031, T23b; RF-031-13, RF-031-17, RF-022-15; H-19 y T-4 del plan 031; ADR-0035).

**El ciclo.** Con el plan de la 022 declarando los estados del destino como su relleno (RF-022-15) el destino lee la excavación de cada periodo (``res_exc_``), que escribe el plan, que lee los estados, que
leen el balance, que lee la curva del destino: destino → curva → balance → estado → plan → destino. Cualquier causa que nazca en el balance o en el estado (un K, una cubicación, el derrame del destino)
llega por herencia al destino, que **vuelve a quedar obsoleto por la causa del propio balance**; el balance, que según la regla de la T21 exige una curva al día, se rehusaba a recalcularse y
«Recalcular lo obsoleto» dejaba el ciclo obsoleto sin salida (``res.balance_curve_missing``; ``docs/trampas.md``).

**La regla.** Al **recalcular** un balance (nunca al crearlo), la curva de un destino obsoleta vale si la operación que la escribió lo está **solo** porque cuelga del balance que se recalcula
(:func:`settles_with`): (1) cuelga de él (lee, directa o indirectamente, algo que el balance escribió: :func:`hanging_from`); (2) **no tiene causa directa** (su parámetro, su perímetro, su apoyo o su
algoritmo no cambiaron desde que se calculó: eso es una causa ajena); y (3) todo lo que lee o comparte (su grupo) y está obsoleto lo produce una operación **del mismo ciclo**. El contenido de la curva sigue
siendo el último válido y el paso siguiente del recálculo (el balance rehecho, el estado, el plan) lo vuelve a comprobar: si la excavación cambia de contenido, el destino queda obsoleto por una causa
directa y la pasada siguiente lo rehace. Una causa ajena sigue rechazándose con ``res.balance_curve_missing``.

Solo lee el proyecto (``core.provenance.graph``); no escribe nada.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict, deque

from ..core.provenance.contract import parse_version
from ..core.provenance.graph import CauseKind, ProvenanceGraph, direct_causes, installed_versions, load_graph

__all__ = ["hanging_from", "settles_with"]


def hanging_from(graph: ProvenanceGraph, operation: str) -> frozenset[str]:
    """``operation`` y toda operación que depende de ella por lo que consume (el cierre hacia abajo del grafo: lee algo que ella o una de las que cuelgan de ella escribieron). Lo de una versión
    cerrada no recibe nada de aguas arriba (como en la cascada de la 008)."""
    below: dict[str, list[str]] = defaultdict(list)
    for uid in graph.operations:
        if graph.closed(uid):
            continue
        for producer in graph.upstream(uid):
            below[producer].append(uid)
    found = {operation}
    pending = deque([operation])
    while pending:
        for uid in below.get(pending.popleft(), ()):
            if uid not in found:
                found.add(uid)
                pending.append(uid)
    return frozenset(found)


def settles_with(conn: sqlite3.Connection, writer: str, balance: str) -> bool:
    """Si la operación ``writer`` (la que escribió la curva de un destino) está obsoleta **solo** por el ciclo del balance ``balance`` (la operación que se recalcula; véase el módulo): cuelga de él, no
    tiene causa directa y lo obsoleto de lo que lee (y de su grupo) es del ciclo. ``False`` si alguna operación no existe o no está hecha. Solo lee."""
    graph = load_graph(conn)
    node = graph.operations.get(writer)
    if node is None or balance not in graph.operations:
        return False
    cycle = hanging_from(graph, balance)
    if writer not in cycle:
        return False
    installed = {op_type: parse_version(version) for op_type, version in installed_versions().items()}
    if direct_causes(graph, node, installed):
        return False
    stale = {str(uid) for (uid,) in conn.execute("SELECT DISTINCT item_uid FROM gb_stale WHERE item_kind = 'operation' AND cause_kind <> ?", (CauseKind.GROUP.value,))}
    siblings = () if node.group_uid is None else tuple(uid for uid in graph.group(node.group_uid) if uid != writer)
    return all(other in cycle or other not in stale for other in (*graph.upstream(writer), *siblings))
