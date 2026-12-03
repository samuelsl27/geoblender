# SPDX-License-Identifier: GPL-3.0-or-later
"""El par de superficies de «Traer las pistas al avance siguiente…»: el MDT de un periodo y el del siguiente (spec 022, T65; HU-022-3; RF-022-31, RF-022-17; D-20; plan 022 S-5; ADR-0034).

Las pistas de la 017 parten de un MDT por su nombre (RF-022-17): ``res_mdt_<plan>_<periodo>``. Para recrearlas sobre el avance siguiente, ``design.road_carry`` necesita **el par de superficies** y no sabe
de planes ni de avances; este módulo es quien **nombra** ese par, desde la estructura del plan, para que ``reserves`` no tenga que importar más de ``design`` (la lista cerrada de la prueba de arquitectura
no se amplía, S-5: lo llama ``bl`` con las dos mitades). Solo lee.

- :func:`period_pair`: el par de un periodo (:class:`PeriodPair`: los nombres del plan y de los dos periodos y los dos MDT). **El último periodo del plan no tiene siguiente**
  (``res.carry_last_period``) y un periodo que no existe se rechaza (``res.carry_unknown_period``), con el plan y el periodo por su nombre; sin escribir nada. :func:`pairs_of`: los de todos los
  periodos menos el último (lo que ofrece el diálogo).
- :func:`advance_plans` y :func:`carry_pair`: los planes que tienen sus avances creados en una versión (``plan_state.advance_codes``) y el par de un periodo de uno de ellos; **sin avances creados en la
  versión, ``res.advance_not_created``** (no hay MDT en ella: los avances son de una versión), nombrando el plan y la versión. Que el MDT siguiente exista de verdad lo comprueba ``design.road_carry``
  (``des.carry_target_missing``: p. ej., un plan al que se añadió un periodo después de crear los avances).
- **Las rampas por guía** (spec 032, T21; RF-032-22; RF-022-31 con la DIFF-022j): el par dice también, por cada frente con rampas por guía en el periodo, cuáles son, la clave que las
  nombra y **la del mismo frente en el periodo siguiente** (adonde se traen; :class:`FrontRamps`, en ``PeriodPair.ramps``); ``design.road_carry.carry_ramps`` las copia con ese par.

Python puro (nivel 10), sin ``design``, ``bpy`` ni librerías externas.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core.versions import read as versions_read
from ..core.versions.model import VersionError
from ..gis.store import StoreProject
from . import plan_state
from . import provenance as declared
from .messages import ResError
from .plan_model import Plan
from .params import ramps_key
from .plan_store import read_plan

__all__ = ["FrontRamps", "PeriodPair", "advance_plans", "carry_pair", "pairs_of", "period_pair"]


@dataclass(frozen=True, slots=True)
class FrontRamps:
    """Las rampas por guía de un frente en un periodo y adónde se traen (spec 032, T21; RF-032-22): el código y el nombre del frente (``front``, ``front_name``), el avance de partida
    para una persona (``place``: el plan, el frente y el periodo), los códigos de sus rampas en él (``codes``, en su orden), la clave que las nombra (``source_key``), la del mismo frente
    en el periodo siguiente (``key``) y las rampas que ese avance ya tiene (``held``). Es lo que ``design.road_carry.carry_ramps`` recibe (su ``RampSlot``)."""

    front: str
    front_name: str
    place: str
    codes: tuple[str, ...]
    source_key: str
    key: str
    held: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PeriodPair:
    """Un periodo y el siguiente de un plan: el código y el nombre del plan (``plan``, ``plan_name``), de cada periodo (``period``, ``period_name``, ``next_period``, ``next_name``) y **el nombre del
    dato del MDT de cada uno** (``source``: el del periodo, de donde parten las pistas; ``target``: el del siguiente, adonde se traen)."""

    plan: str
    plan_name: str
    period: str
    period_name: str
    next_period: str
    next_name: str
    source: str
    target: str
    ramps: tuple[FrontRamps, ...] = ()


def _mdt(plan: str, period: str) -> str:
    return declared.dataset_name(declared.ADVANCE_SURFACE, f"{plan}_{period}")


def pairs_of(plan: Plan) -> tuple[PeriodPair, ...]:
    """El par de cada periodo de ``plan`` menos el último (que no tiene siguiente), en el orden del plan."""
    periods = plan.periods
    return tuple(PeriodPair(plan.code, plan.shown, now.code, now.name, after.code, after.name, _mdt(plan.code, now.code), _mdt(plan.code, after.code), _front_ramps(plan, now.code, after.code))
                 for now, after in zip(periods, periods[1:]))


def _front_ramps(plan: Plan, period: str, after: str) -> tuple[FrontRamps, ...]:
    """Las rampas por guía de cada frente de ``plan`` en el periodo ``period`` y adónde se traen (al mismo frente en ``after``); los frentes sin rampas en él no salen."""
    shown = plan.period(period).shown
    return tuple(FrontRamps(front.code, front.shown, f"Plan «{plan.shown}», frente «{front.shown}», periodo «{shown}»", front.ramps_in(period), ramps_key(plan.code, front.code, period),
                            ramps_key(plan.code, front.code, after), front.ramps_in(after))
                 for front in plan.fronts if front.ramps_in(period))


def period_pair(plan: Plan, period: str) -> PeriodPair:
    """El par del periodo ``period`` (su código) de ``plan``. ``res.carry_unknown_period`` si el plan no lo tiene y ``res.carry_last_period`` si es el último (no hay avance siguiente), con el plan y el
    periodo por su nombre."""
    for index, item in enumerate(plan.periods):
        if item.code != period:
            continue
        if index + 1 >= len(plan.periods):
            raise ResError("res.carry_last_period", obj=f"Plan «{plan.shown}»", field="periodo", value=item.name, plan=plan.shown)
        return pairs_of(plan)[index]
    raise ResError("res.carry_unknown_period", obj=f"Plan «{plan.shown}»", field="periodo", value=period, plan=plan.shown)


def advance_plans(project: StoreProject, version: str) -> tuple[Plan, ...]:
    """Los planes que tienen sus avances creados en la versión ``version`` (uid o código), con sus periodos tal como están guardados hoy y los valores resueltos para esa versión. ``VersionError``
    (``core.version_unknown``) si la versión no existe. Solo lee."""
    with project.read() as conn:
        found = versions_read.version(conn, version)
        if found is None:
            raise VersionError("core.version_unknown", field="versión", value=version, version=version)
        codes = plan_state.advance_codes(conn, found.uid)
        plans = [read_plan(project, code, version=found.uid, conn=conn) for code in codes]
    return tuple(item for item in plans if item is not None)


def carry_pair(project: StoreProject, plan: str, period: str, *, version: str) -> PeriodPair:
    """El par del periodo ``period`` del plan ``plan`` en la versión ``version`` (:func:`period_pair`). ``res.advance_not_created`` si el plan no tiene avances creados en la versión; los demás
    rechazos, los de :func:`period_pair` y ``VersionError``. Solo lee."""
    found = next((item for item in advance_plans(project, version) if item.code == plan), None)
    if found is None:
        raise ResError("res.advance_not_created", obj=f"Plan «{plan}»", field="plan", value=plan, version=version)
    return period_pair(found, period)
