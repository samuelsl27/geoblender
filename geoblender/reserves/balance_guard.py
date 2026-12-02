# SPDX-License-Identifier: GPL-3.0-or-later
"""La hipótesis que cierra el balance (spec 031, T16; HU-031-2; RF-031-14; plan 031 §5.4 A12, P-13, H-22; ADR-0035; principio 2).

**Qué es.** El cálculo de A12, **sin proyecto**: dados dos balances (lo que cada uno leyó, :class:`~reserves.balance_model.BalanceJob`) y los valores de la 011 con que se calculó cada uno, dice si **una
hipótesis está cerrando el balance**: el déficit total pasa de > 0 a 0 (o de 0 a > 0, «al revés») **y** cambió algún K o porcentaje de la 011 que el balance consumió. Es lo que usan **(A)**
``res.balance`` al recalcular (compara con la operación que sustituye, T22) y **(B)** los diálogos del K, de «Aplicar a todas» y de los porcentajes de la 011, antes de aceptar el cambio (T32); en los dos
sitios es **esta** función, de modo que el aviso es el mismo. ``reserves`` no importa nada de ``design`` (P-2).

- :func:`closing_effect` ``(previous, current, params_before, params_after)``: ``previous`` y ``current`` son los dos balances (en (B), el mismo dos veces) y ``params_before`` y ``params_after`` los valores
  de la 011 (clave → número o ``ResolvedParam`` de la operación) con que se calculó cada uno; si no se dan, los de cada balance (``BalanceJob.params``). Da un :class:`~reserves.balance_model.HypothesisFinding`
  por cada K o porcentaje que cambió **y que mueve el balance**, con **su nombre** (nunca su clave, UI-08), el valor anterior, el nuevo y **el efecto en m³**: lo que ese parámetro quita del déficit
  total, evaluando la colocación de A9 (:func:`~reserves.balance_place.place`, con los términos de :func:`~reserves.balance_terms.terms`: el motor de la 011) sobre el balance actual con el valor viejo
  y con el nuevo y **lo demás igual** (positivo si lo cierra, negativo si lo abre; con un solo parámetro, es el déficit de antes menos el de ahora). Un cambio que no cierra ni abre el balance **no avisa**;
  tampoco uno que no se puede comparar (a un lado le falta el K de una unidad con volumen: sin esponjado ni déficit, RF-031-10, nunca se supone un K; o sin periodos).
- **Qué es un parámetro del balance**: el K de una unidad o de un componente (``res.unit.<u>[.<c>].swell``) y el porcentaje de un componente (``res.unit.<u>.<c>.percent``). Una densidad, el K de una
  unidad que no pesa en el balance (sin volumen, o suelta: **lo suelto no se esponja**, H-4) o cualquier otra clave no es una hipótesis del balance y no se nombra. Los porcentajes de una compuesta suman 100
  (``res.percent_sum``): al evaluar uno se vuelven a su valor viejo **los de toda su unidad a la vez**, y el aviso nombra el del componente **estéril** (el que cambia el estéril).
- :func:`require_reason`: **el cambio no se registra sin un motivo** (RF-031-14, H-22). El motivo ya es obligatorio para todo cambio de un parámetro (RF-008-11); lo nuevo es el aviso y que conste: un
  cambio que cierra o abre el balance con un motivo vacío o en blanco se rechaza (``res.balance_hypothesis_no_reason``, con el parámetro, el valor anterior, el nuevo y el efecto) y **no se escribe nada**.
- :func:`parameter_name` y :func:`is_hypothesis_key`: el nombre en los dos idiomas de un K o un porcentaje por la unidad y el componente de la columna, y qué claves lo son.

El **déficit total** es el arrastre al final del último periodo (``Placement.periods[-1].carry_out_m3``); «cabe» es ≤ 10⁻⁹ m³ (la tolerancia de T14). Python puro (nivel 9); las entradas solo se leen; mismas
entradas, mismos bits. Los errores del programa (un tipo que no es el suyo, un K que rechaza la 011, una apertura de un destino sin capacidad) se lanzan tal cual: el aviso no los esconde.
"""

from __future__ import annotations

import math
import numbers
import re
from collections.abc import Mapping, Sequence
from typing import Any

from ..core.params import ResolvedParam
from .balance_model import BalanceCode, BalanceJob, HypothesisFinding
from .balance_place import place
from .balance_terms import terms
from .materials import MaterialColumn, Role
from .messages import Fixed, Named, ResError

__all__ = [
    "closing_effect",
    "is_hypothesis_key",
    "parameter_name",
    "require_reason",
]

_TOLERANCE_M3 = 1e-9
"""Lo que se tolera de déficit (m³) para decir que el estéril «cabe»: el redondeo de la suma, como en T14."""
_KEY = re.compile(r"res\.unit\.([a-z][a-z0-9_]*)(?:\.([a-z][a-z0-9_]*))?\.(swell|percent)")


# --- Las claves y los nombres --------------------------------------------------------------------------------------------------


def _parse(key: object) -> tuple[str, str | None, str] | None:
    """``(unidad, componente, clase)`` de una clave de K (``swell``) o de porcentaje (``percent``); ``None`` si no lo es (un porcentaje siempre es de un componente)."""
    if not isinstance(key, str):
        return None
    found = _KEY.fullmatch(key)
    if found is None:
        return None
    unit, component, kind = found.groups()
    if kind == "percent" and component is None:
        return None
    return unit, component, kind


def is_hypothesis_key(key: object) -> bool:
    """Si ``key`` es la de un K (``res.unit.<u>[.<c>].swell``) o la de un porcentaje (``res.unit.<u>.<c>.percent``) de la 011: lo que RF-031-14 vigila."""
    return _parse(key) is not None


def _label(column: MaterialColumn, unit: str, component: str | None) -> str:
    """El nombre para una persona de lo que lleva el parámetro: la unidad o ``Unidad ▸ Componente`` (los códigos si la columna no los conoce)."""
    try:
        found = column.unit(unit)
    except KeyError:
        return unit if component is None else f"{unit} ▸ {component}"
    if component is None:
        return found.shown
    for item in found.components:
        if item.code == component:
            return f"{found.shown} ▸ {item.name.strip() or item.code}"
    return f"{found.shown} ▸ {component}"


def parameter_name(key: str, column: MaterialColumn) -> Named:
    """El nombre del K o del porcentaje de ``key`` en español y en inglés (UI-08: nunca la clave): «Esponjado (K) de «Estéril 1»», «Esponjado (K) de «Capa útil ▸ Arcilla»» o «Porcentaje de «Capa útil ▸
    Arcilla»». :class:`ValueError` si ``key`` no es la de un K ni la de un porcentaje (:func:`is_hypothesis_key`)."""
    parsed = _parse(key)
    if parsed is None:
        raise ValueError(f"«{key}» no es el K ni el porcentaje de una unidad: no es una hipótesis del balance")
    unit, component, kind = parsed
    label = _label(column, unit, component)
    if kind == "swell":
        return Named(f"Esponjado (K) de «{label}»", f"Swell (K) of «{label}»")
    return Named(f"Porcentaje de «{label}»", f"Share of «{label}»")


def _is_waste_component(column: MaterialColumn, unit: str, component: str | None) -> bool:
    """Si el parámetro de un porcentaje es de un componente **estéril** (o no se sabe: la columna no lo conoce)."""
    if component is None:
        return True
    try:
        found = column.unit(unit)
    except KeyError:
        return True
    for item in found.components:
        if item.code == component:
            return item.role == Role.WASTE
    return True


# --- Evaluar un balance --------------------------------------------------------------------------------------------------------


def _number(value: object) -> float | None:
    """El valor de un parámetro (un número o el ``ResolvedParam`` que anota la operación); ``None`` si no está declarado o no es un número finito."""
    if isinstance(value, ResolvedParam):
        value = value.value
    if value is None or isinstance(value, bool) or not isinstance(value, numbers.Real):
        return None
    found = float(value)
    return found if math.isfinite(found) else None


def _evaluate(job: BalanceJob, params: Mapping[str, Any]) -> tuple[tuple[float, ...], float] | None:
    """Lo disponible en cada periodo (esponjado + excedentes + re-excavación, A8) y el déficit total (A9) del balance ``job`` con los valores ``params`` de la 011; ``None`` si no hay periodos o a una
    unidad con volumen le falta el K (sin esponjado no hay déficit: RF-031-10)."""
    periods = job.plan.periods
    if not periods:
        return None
    found = terms([item.code for item in periods], job.volumes, job.column, params, job.others, job.plan.adjustments, k_origin=job.k_origin,
                  period_names={item.code: item.shown for item in periods}).terms
    if any(item.available_m3 is None for item in found.periods):
        return None
    placed = place(found, job.capacities, job.plan.openings)
    return tuple(item.available_m3 or 0.0 for item in found.periods), placed.periods[-1].carry_out_m3


def _group(key: str, before: Mapping[str, Any], after: Mapping[str, Any]) -> tuple[str, ...]:
    """Las claves que se vuelven a su valor viejo a la vez al evaluar ``key``: ella sola si es un K; si es un porcentaje, los de toda su unidad (suman 100, ``res.percent_sum``)."""
    parsed = _parse(key)
    assert parsed is not None
    if parsed[2] == "swell":
        return (key,)
    return tuple(sorted(other for other in {*before, *after} if (item := _parse(other)) is not None and item[2] == "percent" and item[0] == parsed[0]))


def closing_effect(previous: BalanceJob, current: BalanceJob, params_before: Mapping[str, Any] | None = None, params_after: Mapping[str, Any] | None = None) -> tuple[HypothesisFinding, ...]:
    """Si una hipótesis cierra (o abre) el balance (RF-031-14; A12): lo que dice el módulo.

    ``previous`` y ``current`` son los dos balances que se comparan (:class:`~reserves.balance_model.BalanceJob`; en (B), el balance vigente dos veces); ``params_before`` y ``params_after``, los
    valores de la 011 (K y porcentajes, clave → número o ``ResolvedParam``) con que se calcula cada uno: **si no se dan, los de cada balance** (``BalanceJob.params``). Da, si el déficit total
    pasa de > 0 a 0 (``closed``) o de 0 a > 0 (``opened``) **y** cambió algún K o porcentaje que el balance consume, un :class:`~reserves.balance_model.HypothesisFinding` por cada uno, en el orden de
    sus claves, con su nombre, el valor anterior, el nuevo y el efecto (el déficit que quita al evaluar el balance **actual** con el valor viejo y con el nuevo, lo demás igual). Si no, ``()``.

    No avisa (``()``) si nada cambia, si lo que cambia no mueve el balance, si el déficit no cruza el 0 o si no se pueden comparar (a un lado le falta el K de una unidad con volumen, o no hay periodos):
    nunca se supone un K. :class:`TypeError` si un valor no es de su tipo; lo demás son los errores del programa de :func:`~reserves.balance_terms.terms` y :func:`~reserves.balance_place.place`."""
    for what, job in (("el balance anterior", previous), ("el balance actual", current)):
        if not isinstance(job, BalanceJob):
            raise TypeError(f"{what} es un BalanceJob, no {job!r}")
    for what, params in (("los valores anteriores", params_before), ("los valores nuevos", params_after)):
        if params is not None and not isinstance(params, Mapping):
            raise TypeError(f"{what} son un diccionario de clave a valor, no {params!r}")
    before = dict(previous.params if params_before is None else params_before)
    after = dict(current.params if params_after is None else params_after)
    changed = [key for key in sorted({*before, *after}) if is_hypothesis_key(key) and (old := _number(before.get(key))) is not None and (new := _number(after.get(key))) is not None and old != new]
    if not changed:
        return ()
    old_state, new_state = _evaluate(previous, before), _evaluate(current, after)
    if old_state is None or new_state is None:
        return ()
    old_deficit, new_deficit = old_state[1], new_state[1]
    if old_deficit > _TOLERANCE_M3 and new_deficit <= _TOLERANCE_M3:
        direction = "closed"
    elif old_deficit <= _TOLERANCE_M3 and new_deficit > _TOLERANCE_M3:
        direction = "opened"
    else:
        return ()
    found: list[HypothesisFinding] = []
    for key in changed:
        parsed = _parse(key)
        assert parsed is not None
        if parsed[2] == "percent" and not _is_waste_component(current.column, parsed[0], parsed[1]):
            continue
        reverted = dict(after)
        for member in _group(key, before, after):
            if _number(before.get(member)) is not None:
                reverted[member] = before[member]
        state = _evaluate(current, reverted)
        if state is None or state[0] == new_state[0]:  # el parámetro no mueve lo que hay que colocar: no es una hipótesis de este balance
            continue
        found.append(HypothesisFinding(parameter_name(key, current.column), _number(before[key]) or 0.0, _number(after[key]) or 0.0, state[1] - new_deficit, direction, key))
    return tuple(found)


def require_reason(findings: Sequence[HypothesisFinding], reason: str | None, *, balance: str = "") -> None:
    """**El cambio que cierra o abre el balance no se registra sin un motivo** (RF-031-14, H-22): si ``findings`` (lo que dio :func:`closing_effect`) no está vacío y ``reason`` es ``None``, está vacío o en
    blanco, :class:`~reserves.messages.ResError` ``res.balance_hypothesis_no_reason`` con el parámetro de mayor efecto, el valor anterior, el nuevo y el efecto, y qué hacer: quien lo registra no escribe nada.
    Sin hallazgos no pide nada (el motivo de todo cambio de parámetro ya lo exige la 008, RF-008-11). ``balance`` (opcional) es el nombre del balance para el texto. :class:`TypeError` si un valor no es
    de su tipo."""
    items = tuple(findings)
    for item in items:
        if not isinstance(item, HypothesisFinding):
            raise TypeError(f"un hallazgo de hipótesis es un HypothesisFinding, no {item!r}")
    if reason is not None and not isinstance(reason, str):
        raise TypeError(f"el motivo es un texto, no {reason!r}")
    if not items or (reason is not None and reason.strip()):
        return
    first = max(items, key=lambda item: abs(item.effect_m3))
    raise ResError(BalanceCode.HYPOTHESIS_NO_REASON.value, obj=f"Balance «{balance}»" if balance else "Balance", field="motivo", value=Fixed(abs(first.effect_m3), 1), parameter=first.parameter,
                   previous=first.value_text(first.previous), new=first.value_text(first.new), effect=first.shift)
