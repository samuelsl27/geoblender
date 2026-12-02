# SPDX-License-Identifier: GPL-3.0-or-later
"""El calendario del plan de avances (spec 022, T11; HU-022-2; RF-022-08, 09; plan 022 §5.3.1 y §5.4 A7; D-4, D-19; H-7).

De un :class:`~reserves.plan_model.Plan` da, **sin proyecto**, las fechas y los objetivos de cada periodo (:func:`schedule`: :class:`~reserves.plan_model.PeriodDates`) y los
objetivos de cada frente (:func:`front_targets`: :class:`FrontTarget`). Es la cuenta de A7:

- «**por duración**»: el objetivo del periodo es ``producción × años``; «**por objetivo**»: su duración es ``objetivo / producción`` (años); «**el resto**» (solo el último):
  toma lo que queda hasta agotar los dominios, ``total − Σ objetivos anteriores``, donde el ``total`` alcanzable lo da quien prepara el cálculo (``schedule(total=…)``).
  Un resto que sale de cero o menos (los anteriores ya agotan el total) se rechaza (``res.advance_rest_negative``), porque un periodo sin duración no se calcula.
- La **fecha de fin** de un periodo es ``inicio + ⌊Σ años × días por año + 0,5⌋`` días, con la suma de los años **acumulados** hasta él (no se redondea cada periodo y se suma:
  el error no se acumula) y el redondeo al día más próximo, **la mitad hacia arriba** (no el ``round`` de Python, que lleva la mitad al par). El **inicio** de un periodo es el
  fin del anterior. Los ``days_per_year`` son los del plan (365,25 por defecto, ADOPTADO «sin confirmar», D-19: ``t/año`` no se convierte a días en ``core.units``).
- El **objetivo acumulado de un frente** en el periodo ``k`` es ``Σ_{j≤k} reparto(f, j) × objetivo(j)`` y el objetivo **de su periodo**, ``reparto(f, k) × objetivo(k)``
  (la base de la tolerancia, H-5).
- La magnitud del plan (``t`` o ``m3``, D-4) elige las claves que se leen (``production_t`` o ``production_m3``; ``target_t`` o ``target_m3``) y la unidad de las cifras.

**Lo que se calcula es el dato** (float64 exacto): los años y los objetivos no se redondean. Los dos decimales de la duración son solo de presentación (:func:`shown_years`).

**Puro y sin estado ni caché** (RF-022-09): todo sale de las entradas (el plan y el ``total``); nada se guarda entre llamadas ni aparte del plan. Por eso «cambiar la producción»
**solo se traduce en obsolescencia por el grafo de la 008** (las fechas, los avances y las cifras que dependen de la producción quedan obsoletos como cualquier otro
resultado de una operación de proyecto, plan 022 §5.4 A7) y aquí no hay nada que invalidar: otra producción da otras fechas y otros objetivos. La prueba con proyecto llega en
la T32.

**Qué se rechaza** (en este orden, sin calcular nada; todo lo hace :meth:`~reserves.plan_model.Plan.validate` salvo lo que falta): la estructura (``res.plan_invalid``, con la
fecha de inicio que no es ``AAAA-MM-DD`` y su valor), cada valor fuera de su rango con su clave (``core.param_out_of_range``: una producción, una duración o un objetivo cero o
negativos, unos días por año ≤ 0), los repartos que no suman 100 % y los dominios que se solapan; y lo que falta para calcular (``res.advance_param_missing``: la fecha de inicio,
la producción, el modo de un periodo, su duración o su objetivo, el reparto de un frente en un periodo). Un resto sin el ``total`` alcanzable o un fin más allá del año 9999 son
errores del programa (:class:`ValueError`). Python puro, sin ``bpy``.
"""

from __future__ import annotations

import datetime
import math
import numbers
from collections.abc import Sequence
from dataclasses import dataclass

from .messages import ResError
from .plan_lacking import lacking_error
from .plan_model import SHARE_TOTAL, PeriodDates, Plan
from .params import PeriodParam, PlanParam, period_key, plan_key, share_key

__all__ = [
    "YEARS_DECIMALS",
    "FrontTarget",
    "front_targets",
    "schedule",
    "shown_years",
]

YEARS_DECIMALS = 2
"""Los decimales con que se **presenta** la duración en años (RF-022-09); el dato no se redondea."""


@dataclass(frozen=True, slots=True)
class FrontTarget:
    """El objetivo de un frente (``front``: su código) en un periodo (``period``: su código), en la magnitud del plan (t o m³; RF-022-09, A7): el objetivo **de su periodo**
    (``period_target``, ``reparto × objetivo del periodo``: la base de la tolerancia de la calibración, H-5) y el objetivo **acumulado** (``cumulative``, ``Σ_{j≤k}
    reparto(f, j) × objetivo(j)``). **CALCULADO**: nunca se guarda como valor del plan."""

    front: str
    period: str
    period_target: float
    cumulative: float


def shown_years(years: float) -> float:
    """La duración ``years`` para presentarla, con :data:`YEARS_DECIMALS` decimales (el dato, sin redondear, es ``years``)."""
    return round(years, YEARS_DECIMALS)


def _unit(magnitude: str) -> str:
    """La unidad de la magnitud para los textos: ``t`` o ``m³``."""
    return "t" if magnitude == "t" else "m³"


def _missing(plan: Plan, key: str) -> ResError:
    """``res.advance_param_missing`` con el plan y el valor que falta, por su nombre (``reserves.plan_lacking``)."""
    return lacking_error(plan, (key,))


def schedule(plan: Plan, *, total: float | None = None) -> tuple[PeriodDates, ...]:
    """Las fechas y los objetivos de cada periodo de ``plan``, en su orden (:class:`~reserves.plan_model.PeriodDates`; RF-022-08, 09; A7).

    ``total`` es el total alcanzable de los dominios en la magnitud del plan (t o m³), el que toma «el resto»; solo se usa si el plan tiene un periodo «el resto» (y entonces
    es obligatorio: ``ValueError`` sin él). Un plan sin periodos da ``()``.

    Rechazos, sin calcular nada: ``res.plan_invalid`` (estructura, con la fecha de inicio que no es ``AAAA-MM-DD``), :class:`~core.params.ParamError` (un valor fuera de su rango,
    con su clave y su rango), ``res.advance_share_sum`` y ``res.advance_domains_overlap`` (:meth:`~reserves.plan_model.Plan.validate`), ``res.advance_param_missing`` (lo que
    falta, con su clave) y ``res.advance_rest_negative`` (el resto de cero o menos). El plan no se modifica; la función es pura y sin caché."""
    plan.validate()
    if total is not None and (isinstance(total, bool) or not isinstance(total, numbers.Real) or not math.isfinite(total)):
        raise ValueError(f"el total alcanzable es un número real finito, no {total!r}")
    if not plan.periods:
        return ()
    magnitude = plan.effective_magnitude
    if plan.start_date is None:
        raise _missing(plan, plan_key(plan.code, PlanParam.START_DATE))
    production = plan.production(magnitude)
    if production is None:
        raise _missing(plan, plan_key(plan.code, f"production_{magnitude}"))
    start = datetime.date.fromisoformat(plan.start_date)  # ya comprobada por validate (AAAA-MM-DD, existe)
    days_per_year = plan.effective_days_per_year

    targets: list[float] = []
    years: list[float] = []
    for period in plan.periods:
        if period.mode is None:
            raise _missing(plan, period_key(plan.code, period.code, PeriodParam.MODE))
        if period.is_rest:
            if total is None:
                raise ValueError(f"el periodo «{period.code}» es «el resto» y falta el total alcanzable de los dominios (total=…)")
            target = float(total) - math.fsum(targets)
            if target <= 0.0:
                raise ResError("res.advance_rest_negative", obj=f"Plan de avances «{plan.shown}»", field=period_key(plan.code, period.code, PeriodParam.MODE),
                               value=target, period=period.shown, unit=_unit(magnitude))
            duration = target / production
        elif period.mode == "years":
            if period.years is None:
                raise _missing(plan, period_key(plan.code, period.code, PeriodParam.YEARS))
            duration = period.years
            target = production * duration
        else:
            wanted = period.target(magnitude)
            if wanted is None:
                raise _missing(plan, period_key(plan.code, period.code, f"target_{magnitude}"))
            target = wanted
            duration = target / production
        targets.append(target)
        years.append(duration)

    found: list[PeriodDates] = []
    begin = start
    for position, period in enumerate(plan.periods):
        elapsed = math.fsum(years[:position + 1])
        try:
            end = start + datetime.timedelta(days=math.floor(elapsed * days_per_year + 0.5))
        except OverflowError:
            raise ValueError(f"el periodo «{period.code}» termina {elapsed:g} años después de {start}, más allá del calendario") from None
        found.append(PeriodDates(period.code, begin, end, years[position], targets[position], math.fsum(targets[:position + 1]), period.is_rest))
        begin = end
    return tuple(found)


def front_targets(plan: Plan, dates: Sequence[PeriodDates]) -> tuple[FrontTarget, ...]:
    """El objetivo de cada frente de ``plan`` en cada periodo de ``dates`` (la salida de :func:`schedule`), por frente y, dentro, por periodo (RF-022-09; A7): ``period_target`` =
    ``reparto × objetivo del periodo / 100`` y ``cumulative`` = su suma hasta ese periodo. Un plan sin frentes da ``()``.

    ``res.advance_param_missing`` (con la clave del reparto) si un frente no tiene reparto en un periodo; los demás rechazos, los de :meth:`~reserves.plan_model.Plan.validate`
    (repartos que no suman 100 %). :class:`ValueError` si ``dates`` no son los periodos del plan. Pura y sin caché."""
    plan.validate()
    chosen = tuple(dates)
    if [item.period for item in chosen] != [period.code for period in plan.periods]:
        raise ValueError("las fechas no son las de los periodos del plan: se calculan con schedule(plan)")
    found: list[FrontTarget] = []
    for front in plan.fronts:
        shares: list[float] = []
        for item in chosen:
            share = front.share(item.period)
            if share is None:
                raise _missing(plan, share_key(plan.code, front.code, item.period))
            shares.append(share * item.target / SHARE_TOTAL)
        for position, item in enumerate(chosen):
            found.append(FrontTarget(front.code, item.period, shares[position], math.fsum(shares[:position + 1])))
    return tuple(found)
