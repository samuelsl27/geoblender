# SPDX-License-Identifier: GPL-3.0-or-later
"""El aviso de «no cabe» **al proponer los avances de la 022** (spec 031, T39; HU-031-3; RF-031-16; plan 031 §5.4 A11 y A12; hallazgo A-1 de la verificación única).

RF-031-16 pide avisar de que un periodo no cabe «al calcular el balance **y al proponer los avances de la 022**», sin esperar al final del plan. «Calcular avances» (022) deja en memoria las cifras de cada
avance (``AdvanceFigures``: la cubicación de cada periodo, con su estéril in situ por unidad) y **aún no ha creado** ``res_adv_<plan>``: esta función se las da al balance como **la fuente de los
periodos que leen ese plan de avances** (:class:`~reserves.balance_store.ProposedVolumes`) y llama a **la misma función de colocar** —``balance_store.prepare_balance_units`` y ``calculate``, que llaman a
``balance_terms`` y ``balance_place``: ni una línea de cálculo propia (plan 031, A11: «es la misma función con los términos del plan de la 022»)—. Lee los planes del balance del proyecto, sus destinos
(la curva de capacidad de cada uno **por su papel**, como el balance: no importa la geometría de ``design``, P-2) y los K de la 011; **no escribe nada**.

- **A quién avisa**: a cada plan del balance que tiene algún periodo cuyo estéril sale **de este plan de avances** (``kind="advances"`` y la misma fuente); no a los de cubicaciones por unidades ni a los de
  otro plan. **Sin plan del balance (o ninguno de este plan), no hay nada que leer ni que decir**: «Calcular avances» queda como estaba.
- **Qué avisa**: solo de que un periodo no cabe (``res.balance_deficit``: el periodo, el déficit acumulado, los destinos llenos y el K máximo de ese periodo; uno por periodo en que sigue sin caber); lo demás del
  balance (la holgura, lo cerrado sin usar) es del balance, no de la propuesta. **Un plan que cabe no dice nada.**
- **Lo que no se puede comprobar no es un error de «Calcular avances»**: un destino sin curva al día, sin prioridad o sin la capacidad de un periodo, un periodo que los avances propuestos no tienen… se dice
  con su causa (:attr:`AdvanceBalanceWarning.problem`) y los demás planes se comprueban igualmente. Un plan del balance mal declarado o un proyecto en solo lectura no frenan la propuesta.
- **Por pasos** (:func:`advance_balance_steps`: cada ``yield``, una lectura corta) y sin dejar nada si se cierran a mitad.

Python puro con numpy (nivel 9); no importa ``design`` (la lista cerrada ``reserves → design`` no se amplía), ``bpy`` ni escribe desde un worker.
"""

from __future__ import annotations

import logging
from collections.abc import Generator
from dataclasses import dataclass, field
from typing import Any

from ..core.errors import GeoblenderError
from . import balance_plan_store, balance_store
from .advance_figures import AdvanceFigures
from .balance_model import BalanceFinding, FindingCode
from .balance_store import BalanceRequest, ProposedVolumes
from .tonnage import ALL_DOMAINS

__all__ = ["AdvanceBalanceWarning", "advance_balance_steps", "advance_balance_warnings", "proposed_volumes"]

LOGGER = logging.getLogger("geoblender.reserves")

_VOLUME = "volume_m3"


# --- Lo que da ------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceBalanceWarning:
    """Lo que dice un plan del balance (su ``plan``, el código, y su ``name``) de los avances que se proponen: sus avisos de que un periodo no cabe (``findings``: ``res.balance_deficit``, uno por periodo en
    que sigue sin caber) o, si no se pudo comprobar, **por qué** (``problem``: el error de la preparación, con su texto en los dos idiomas). Sin ninguno de los dos, el plan cabe y no dice nada
    (:attr:`says_something`)."""

    plan: str
    name: str
    findings: tuple[BalanceFinding, ...] = ()
    problem: Exception | None = field(default=None)

    def __post_init__(self) -> None:
        object.__setattr__(self, "findings", tuple(self.findings))
        for item in self.findings:
            if not isinstance(item, BalanceFinding) or item.code != FindingCode.DEFICIT.value:
                raise ValueError(f"el aviso de los avances propuestos es el de que un periodo no cabe ({FindingCode.DEFICIT.value}), no {item!r}")

    @property
    def says_something(self) -> bool:
        """Si el plan avisa de algo: un periodo que no cabe o algo que no se pudo comprobar."""
        return bool(self.findings) or self.problem is not None


# --- Los avances propuestos como fuente ---------------------------------------------------------------------------------------------


def proposed_volumes(code: str, figures: AdvanceFigures) -> ProposedVolumes:
    """El estéril in situ de los avances propuestos ``figures`` del plan ``code`` como los leería el balance de ``res_adv_`` (:func:`~reserves.balance_store.volumes_of_table`: **la misma lectura**): de cada
    periodo, la fila del total de cada unidad (todos los dominios, sin banco ni componente, el volumen in situ, con valor), en el orden de la tabla. ``TypeError`` si no son unas ``AdvanceFigures`` y
    ``ValueError`` si ``code`` no es un texto con contenido (errores del programa)."""
    if not isinstance(figures, AdvanceFigures):
        raise TypeError(f"los avances propuestos son unas AdvanceFigures, no {figures!r}")
    found: dict[str, tuple[tuple[str, float], ...]] = {}
    for table in figures.tables:
        found[table.advance] = tuple((str(entry.row.unit), float(entry.row.value)) for entry in table.rows
                                     if entry.row.quantity == _VOLUME and entry.row.domain == ALL_DOMAINS and entry.row.bench is None and entry.row.unit is not None
                                     and entry.row.component is None and entry.row.value is not None)
    return ProposedVolumes(code, found)


# --- El aviso -----------------------------------------------------------------------------------------------------------------------


def advance_balance_steps(project: Any, *, version: str, code: str, figures: AdvanceFigures) -> Generator[None, None, tuple[AdvanceBalanceWarning, ...]]:
    """Las unidades (cada ``yield``, una lectura corta: ≤ 0,05 s) de comprobar los planes del balance del proyecto que leen el plan de avances ``code`` (de la versión ``version``, uid o código) con los avances
    propuestos ``figures``; devuelve un :class:`AdvanceBalanceWarning` por cada plan comprobado, en el orden en que se crearon (también los que caben: no dicen nada). **Solo lee.** Cerrarlas a mitad no
    deja nada. Lo que no se puede comprobar de un plan (``GeoblenderError``: un destino sin curva, un periodo que falta…) va en su ``problem``; no se lanza."""
    proposed = proposed_volumes(code, figures)
    with project.read() as conn:
        stored = balance_plan_store.read_balances(conn)
    found: list[AdvanceBalanceWarning] = []
    yield
    for item in stored:
        try:
            plan = balance_plan_store.read_balance(project, item.code, version=version)
        except GeoblenderError as error:  # un plan que no se lee (la versión) tampoco se puede comprobar
            LOGGER.warning("No se pudo leer el plan del balance «%s» para avisar al proponer los avances", item.code, exc_info=error)
            found.append(AdvanceBalanceWarning(item.code, item.name, problem=error))
            continue
        yield
        if plan is None or not any(proposed.covers(period) for period in plan.periods):
            continue
        try:
            prepared = yield from balance_store.prepare_balance_units(project, BalanceRequest(item.code), version=version, proposed=proposed)
            yield
            outcome = balance_store.calculate(prepared.job)
        except GeoblenderError as error:  # lo que el balance rechaza (res.balance_*) o el proyecto (solo lectura): se dice, no se rompe la propuesta
            found.append(AdvanceBalanceWarning(item.code, item.name, problem=error))
            continue
        findings = tuple(entry for entry in outcome.table.findings if entry.code == FindingCode.DEFICIT.value)
        found.append(AdvanceBalanceWarning(item.code, item.name, findings))
        yield
    return tuple(found)


def advance_balance_warnings(project: Any, *, version: str, code: str, figures: AdvanceFigures) -> tuple[AdvanceBalanceWarning, ...]:
    """:func:`advance_balance_steps` de una vez (sin ceder el hilo): los avisos de cada plan del balance que lee el plan de avances ``code``."""
    work = advance_balance_steps(project, version=version, code=code, figures=figures)
    while True:
        try:
            next(work)
        except StopIteration as stop:
            found: tuple[AdvanceBalanceWarning, ...] = stop.value
            return found
