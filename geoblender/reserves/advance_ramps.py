# SPDX-License-Identifier: GPL-3.0-or-later
"""Las rampas por guía de los avances, por su nombre, y quitar una de un avance (spec 032, T32; HU-032-5; RF-032-21 y 22; UI-04, UI-13, UI-18).

Una rampa por guía de un avance es **la misma definición** que la de una corta (``des_pit_ramp`` y ``des.pitramp.{q}.*``); el plan nombra por avance los códigos de las suyas en
``res.plan.{p}.ramps.{f}.{i}`` (spec 032, T31; ``reserves.params.ramps_key``). Lo que este módulo da a «Quitar una rampa de un avance…» (``bl.ops.res_plan_ramp``):

- :func:`advance_ramps`: **solo lee** las rampas de los avances de **todos** los planes del proyecto con los valores de una versión (:class:`AdvanceRampRef`: el plan, el frente, el periodo y el
  código de la rampa, con el nombre que les dio la persona a los tres primeros y la clave del valor), en el orden de los planes, los frentes y los periodos;
- :func:`remove_advance_ramp`: **quita** la rampa de su avance —el valor de la versión, sin ella y con los demás códigos en su orden (vacío si era la única)— con la fuente, el decisor y el motivo de quien
  la quita, en una transacción. **No borra** la definición de la rampa ni su guía (se puede volver a añadir con «Rampa por guía…»): solo cambia el valor del plan, como el panel de parámetros, y lo que
  sigue a ese cambio (los avances del plan quedan obsoletos con la clave por causa: RF-015-16) lo hace quien llama. Si la rampa ya no es de ese avance (la lista se leyó antes), se rechaza sin escribir
  nada (``res.advance_ramp_not_held``).

Sin ``bpy``; ``core`` y ``reserves`` (nivel 9).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from ..core.datasets import registry as dataset_registry
from ..core.params import ParameterStore
from ..core.provenance.stale import OPERATION, item_causes
from . import provenance as declared
from .messages import ResError
from .params import ramps_key
from .plan_model import ramp_codes
from .plan_store import read_plan, read_plans

__all__ = ["AdvanceRampRef", "advance_ramps", "advances_state", "remove_advance_ramp"]


@dataclass(frozen=True, slots=True)
class AdvanceRampRef:
    """Una rampa por guía de un avance: el código y el nombre de su ``plan``, de su ``front`` y de su ``period``, el código de la rampa (``ramp``) y la clave del valor que la nombra (``key``,
    ``res.plan.{p}.ramps.{f}.{i}``)."""

    plan: str
    plan_name: str
    front: str
    front_name: str
    period: str
    period_name: str
    ramp: str
    key: str

    @property
    def advance_name(self) -> str:
        """El avance para una persona: «Plan · Frente · Periodo»."""
        return f"{self.plan_name} · {self.front_name} · {self.period_name}"


@contextmanager
def _reading(project: object, conn: sqlite3.Connection | None) -> Iterator[sqlite3.Connection]:
    if conn is not None:
        yield conn
        return
    with project.read() as found:  # type: ignore[attr-defined]
        yield found


def advance_ramps(project: object, version_uid: str, *, conn: sqlite3.Connection | None = None) -> tuple[AdvanceRampRef, ...]:
    """Las rampas por guía de los avances de los planes del proyecto con los valores de la versión ``version_uid`` (véase el módulo), en el orden de los planes, de sus frentes, de sus periodos y de
    los códigos de cada avance. Ninguna sin planes o sin rampas. Solo lee."""
    found: list[AdvanceRampRef] = []
    with _reading(project, conn) as reading:
        for stored in read_plans(reading):
            plan = read_plan(project, stored.code, version=version_uid, conn=reading)  # type: ignore[arg-type]
            if plan is None:
                continue
            for front in plan.fronts:
                for period in plan.periods:
                    for code in front.ramps_in(period.code):
                        found.append(AdvanceRampRef(plan.code, plan.shown, front.code, front.shown, period.code, period.shown, code, ramps_key(plan.code, front.code, period.code)))
    return tuple(found)


def advances_state(project: object, version_uid: str, plan: str, *, conn: sqlite3.Connection | None = None) -> str | None:
    """El estado de los avances **creados** del plan ``plan`` en la versión ``version_uid``, según la caché de lo obsoleto de la 008: ``"stale"`` (obsoletos, con su causa), ``"current"`` (al día) o
    ``None`` (el plan no tiene avances creados en la versión). Lo que usa quien cambia las rampas de un avance para decir **de verdad** si quedaron obsoletos (RF-032-02, RF-032-22): unos avances
    calculados antes de que la operación leyera las rampas siguen al día al añadirles una. Solo lee."""
    with _reading(project, conn) as reading:
        found = dataset_registry.get(reading, declared.dataset_name(declared.ADVANCE_TABLE, plan), version_uid=version_uid)
        if found is None or not found.live or not found.operation_uid:
            return None
        return "stale" if item_causes(reading, OPERATION, found.operation_uid) else "current"


def remove_advance_ramp(project: object, ref: AdvanceRampRef, *, version_uid: str, source: str, decided_by: str, reason: str) -> str | None:
    """Quita la rampa de ``ref`` de su avance en la versión ``version_uid`` (véase el módulo), con la fuente ``source``, el decisor ``decided_by`` y el motivo ``reason``, en una transacción; devuelve
    el valor que queda (los demás códigos separados por comas, o ``None`` si era la única). ``ResError`` ``res.advance_ramp_not_held`` si la rampa ya no es de ese avance (sin escribir nada);
    :class:`TypeError` si ``ref`` no es un :class:`AdvanceRampRef`; :class:`ValueError` si un texto está en blanco (errores del programa)."""
    if not isinstance(ref, AdvanceRampRef):
        raise TypeError(f"la rampa que se quita es un AdvanceRampRef, no {ref!r}")
    for text, what in ((source, "la fuente"), (decided_by, "quien decide"), (reason, "el motivo")):
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"{what} de quitar una rampa de un avance no puede quedar en blanco")
    store = ParameterStore(project)  # type: ignore[arg-type]
    with project.write_transaction() as conn:  # type: ignore[attr-defined]
        record = store.get(ref.key, version=version_uid, conn=conn)
        held = ramp_codes(None if record is None else record.value)
        if record is None or ref.ramp not in held:
            raise ResError("res.advance_ramp_not_held", obj=f"Avance «{ref.advance_name}»", field="rampas", value=ref.ramp, advance=ref.advance_name)
        value = ", ".join(code for code in held if code != ref.ramp) or None
        store.change(conn, ref.key, value=value, kind="ADOPTADO", source=source.strip(), source_kind="person", decided_by=decided_by.strip(), reason=reason.strip(), version=version_uid)
    return value
