# SPDX-License-Identifier: GPL-3.0-or-later
"""El modelo del balance de tierras (spec 031, T04; HU-031-2, HU-031-3; RF-031-09, 10, 11, 12, 14, 15, 16; plan 031 §5.1, §5.2.2, §5.3.1 y §5.4 A8 a A12; ADR-0027, ADR-0035).

**Lo define esta tarea y las demás no lo editan** (T12 a T16, T21, T22 y T29 a T32 lo usan; HT-1 de las notas de ``tasks.md``): si una tarea posterior necesita un campo, para y lo avisa. Un plan del
balance son **dos cosas**, como el plan de avances (:mod:`reserves.plan_model`) y la columna de materiales (:mod:`reserves.materials`): su **estructura** (periodos, destinos abiertos en cada uno, periodos
que declaran excedentes y entidades de relleno asignadas a un periodo; cada periodo con su **código inmutable** ``[a-z][a-z0-9_]*``, su nombre y su orden; la guarda :mod:`reserves.balance_plan_store` en
las tablas ``res_balplan*`` del proyecto) y sus **valores** (los excedentes de las compensaciones y la re-excavación interna de cada periodo, que son parámetros de versión ``res.balance.{b}.adj.{p}.*``
de :mod:`reserves.params`, **sin valor por defecto**: H-21). Aquí viven los dos y lo que lee y da el cálculo, como datos puros de Python (nivel 9): ni una consulta, ni un proyecto, ni una coordenada.

- **El plan.** :class:`BalancePlan` con sus :class:`Period` (la fuente del estéril de cada uno: una cubicación por unidades de la 011, ``units``, o un periodo del plan de avances de la 022, ``advances``;
  H-3, P-11), :class:`Opening` (qué destino está abierto en qué periodo), :class:`Adjustment` (los excedentes y la re-excavación declarados de un periodo) y :class:`FillUse` (a qué periodo cuenta lo que
  coloca otra entidad de relleno, H-5). :meth:`BalancePlan.validate` rechaza lo que no vale **antes de guardar** (:class:`BalancePlanError`, ``res.balplan_invalid`` con la lista de problemas; un valor
  fuera de su rango, ``ParamError`` con la clave): nada se calcula ni se guarda con ello.
- **Lo que se lee** (:class:`BalanceJob`: todo lo leído y **nada del proyecto**; lo que ``AdvanceJob`` a la 022): el estéril in situ por unidad y periodo (:class:`PeriodVolumes`), la columna de materiales,
  los parámetros de la 011 ya resueltos (K y porcentajes) y de dónde sale cada uno, lo colocado por las demás entidades de relleno (:class:`OtherFill`) y la capacidad de cada destino
  (:class:`DumpCapacity`: **un dato** que el balance lee por su papel; el balance no importa nada de ``design``, P-2).
- **Lo que da el cálculo.** Los términos de A8 (:class:`UnitTerm`, :class:`PeriodTerms`, :class:`Terms`), la colocación de A9 (:class:`DumpPlacement`, :class:`PeriodPlacement`, :class:`Stranded`,
  :class:`Placement`) y la tabla de A11 (:class:`BalanceRow`, :class:`BalanceTable`) con sus hallazgos (:class:`BalanceFinding`; la hipótesis que cierra el balance es :class:`HypothesisFinding`, A12).
- **Los códigos** de lo que la preparación no puede dar (:class:`BalanceCode`), de los avisos (:class:`FindingCode`) y de las notas (:class:`NoteCode`): su valor **es** el código de
  :mod:`reserves.messages`; el texto, en español y en inglés, y la gravedad son de ahí.

La validación al construir es de **tipos y de forma** (``TypeError`` si un valor no es de su tipo, ``ValueError`` si no es de su forma): un código mal escrito de un periodo o un destino que no existe **no**
se rechaza al construir (lo dice :meth:`BalancePlan.problems`), como en la 022. **El K máximo admisible puede salir menor que 1** (ni sin esponjar cabe): se da tal cual. Una unidad sin K da el balance
**sin esponjado ni diferencia** (``None``) y nunca se supone un K (RF-031-10). Python puro (nivel 9).
"""

from __future__ import annotations

import math
import numbers
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from ..core.constraints.model import constraint_code
from .materials import MaterialColumn
from .messages import MESSAGES, Fixed, Named, ResError, render
from .params import BalanceParam, balance_key, check_balance_value
from .plan_model import Problem, _identities

__all__ = [
    "K_SOURCES",
    "PERIOD_SOURCES",
    "Adjustment",
    "BalanceCode",
    "BalanceFinding",
    "BalanceJob",
    "BalancePlan",
    "BalancePlanError",
    "BalanceRow",
    "BalanceTable",
    "DumpCapacity",
    "DumpPlacement",
    "FillUse",
    "FindingCode",
    "HypothesisFinding",
    "NoteCode",
    "Opening",
    "OtherFill",
    "Period",
    "PeriodPlacement",
    "PeriodTerms",
    "PeriodVolumes",
    "Placement",
    "Stranded",
    "Terms",
    "UnitTerm",
    "K_DECIMALS",
    "element_code",
    "k_text",
    "is_dump_code",
    "is_entity_code",
]

PERIOD_SOURCES: tuple[str, ...] = ("units", "advances")
"""De dónde sale el estéril de un periodo (H-3, P-11): ``units``, una cubicación por unidades de la 011 (``res_vol_<nombre>``: la fuente es su nombre) o ``advances``, el plan de avances de la 022 de la
versión (``res_adv_<nombre>``: la fuente es el nombre del plan y el código del periodo es el del plan)."""
K_SOURCES: tuple[str, ...] = ("version", "project")
"""De dónde sale el K o el porcentaje de una unidad (RF-011-21): el valor propio de la versión o el del proyecto (versión → proyecto)."""
DIRECTIONS: tuple[str, ...] = ("closed", "opened")
"""El sentido de una hipótesis que mueve el balance (RF-031-14): lo ``closed`` (de déficit a cierre) o lo ``opened`` (de cierre a déficit)."""

_CODE = re.compile(r"[a-z][a-z0-9_]*")
_ENTITY_CODE = re.compile(r"[A-Z]{2,5}-[0-9]{3,}")
_DUMP_CODE = re.compile(r"DMP-[0-9]{3,}")
_EPS = 1e-9


K_DECIMALS = 2
"""Los decimales del K (el esponjamiento y el máximo admisible) en lo que lee una persona: el formato de su magnitud (UI-07; plan 031 §5.5). **Solo presentación**: la cifra no se redondea."""
_K_MOST = 6
"""Los decimales de un K declarado que nunca se pasan al escribirlo."""
_KMAX_SLACK = 2e-9
"""La tolerancia, **relativa** a máx(1, K), con que se trunca el K máximo admisible al escribirlo (T48): un valor que se queda a menos de ella por debajo de una centésima se lee como esa centésima. Es el
doble de la resolución de la bisección que lo calcula (10⁻⁹ relativo, ``balance_place._K_RESOLUTION``), que **se queda por debajo** del K exacto (un 1,06 exacto sale 1,05999999959; un 4,07, 4,06999999657),
y cubre el error de coma flotante (1,0599999999999998). Un valor que de verdad no llega a la centésima (1,0599, a 10⁻⁴ de 1,06) se trunca."""


class _MaximumK(Fixed):
    """Un K máximo admisible como se escribe (T48; decisión de Samuel del 30/11/2026): **truncado a la baja** a sus decimales, nunca redondeado al más próximo, para que no se lea como «el K con el que todavía
    cabe» uno con el que no cabe (1,0593 es «1,05»); con la tolerancia :data:`_KMAX_SLACK` y, por debajo de 1, como mucho «0,99» (no se lee «1,00» donde se avisa de que es menor que 1). Vale lo que vale: la
    cifra no cambia."""

    def shown(self, language: str) -> str:
        value, step = float(self), 10**self.decimals
        units = math.floor((value + _KMAX_SLACK * max(1.0, value)) * step)
        if value < 1.0:
            units = min(units, step - 1)
        return Fixed(units / step, self.decimals).shown(language)


def k_text(value: float, *, declared: bool = False) -> Fixed:
    """``value``, un K, como se escribe (un :class:`~reserves.messages.Fixed`: vale lo que vale), con :data:`K_DECIMALS` decimales. Un K **declarado** por una persona conserva los suyos si tiene más (no se
    escribe otro valor que el suyo). Sin ``declared`` es el **K máximo admisible** (el único K calculado que se escribe): sale **truncado a la baja** (:class:`_MaximumK`; T48)."""
    if declared:
        return Fixed(value, max(K_DECIMALS, len(f"{float(value):.{_K_MOST}f}".partition(".")[2].rstrip("0"))))
    return _MaximumK(value, K_DECIMALS)


# --- Los enumerados y los códigos de mensaje ------------------------------------------------------------------------------


class BalanceCode(StrEnum):
    """Los códigos de lo que la preparación o el cálculo del balance no puede dar (RF-031-09, 10, 13, 15; plan 031 §5.4): un **rechazo** que dice qué hacer y no calcula nada. ``NO_WASTE_UNIT`` (la
    columna no tiene unidad estéril), ``SOURCE_MISSING`` (no hay la cubicación o el plan de un periodo), ``NO_PERIODS``, ``NO_DUMPS`` (ningún destino abierto), ``CURVE_MISSING`` (un destino sin curva de
    capacidad al día), ``PERIOD_UNKNOWN``, ``OTHER_FILL_UNKNOWN`` (una entidad sin ninguna cifra de relleno), ``NOT_CREATABLE``, ``CODE_TAKEN`` (la versión ya tiene el balance) y ``HYPOTHESIS_NO_REASON`` (un cambio que cierra o
    abre el balance no se registra sin un motivo, RF-031-14; T16)."""

    NO_WASTE_UNIT = "res.balance_no_waste_unit"
    SOURCE_MISSING = "res.balance_source_missing"
    NO_PERIODS = "res.balance_no_periods"
    NO_DUMPS = "res.balance_no_dumps"
    CURVE_MISSING = "res.balance_curve_missing"
    PERIOD_UNKNOWN = "res.balance_period_unknown"
    OTHER_FILL_UNKNOWN = "res.balance_other_fill_unknown"
    NOT_CREATABLE = "res.balance_not_creatable"
    CODE_TAKEN = "res.balance_code_taken"
    HYPOTHESIS_NO_REASON = "res.balance_hypothesis_no_reason"


class FindingCode(StrEnum):
    """Los avisos que dan los hallazgos del balance (RF-031-10, 14, 16; plan 031 §5.4 A8 a A12): **un aviso**, nunca un error ni corrige nada, y no impide crear el balance. ``K_MISSING`` (una unidad con
    volumen sin K), ``ADJUST_MISSING`` (un excedente o una re-excavación sin declarar, que no cuenta), ``MISSING_FILL`` (las demás entidades piden más de lo disponible: no es un déficit de capacidad),
    ``DEFICIT`` (el estéril esponjado no cabe, con el periodo, el déficit acumulado, los destinos llenos y el K máximo), ``STRANDED`` (un destino se cierra con capacidad sin usar, H-6), ``KMAX_BELOW_ONE``,
    ``CLOSED_BY_HYPOTHESIS`` (un cambio de K o de un porcentaje cierra el balance), ``OPENED_BY_HYPOTHESIS`` (al revés: lo abre; T16) y ``OTHER_FILL_NO_PERIOD`` (una entidad sin periodo en los
    usos, H-5)."""

    K_MISSING = "res.balance_k_missing"
    ADJUST_MISSING = "res.balance_adjust_missing"
    MISSING_FILL = "res.balance_missing_fill"
    DEFICIT = "res.balance_deficit"
    STRANDED = "res.balance_stranded"
    KMAX_BELOW_ONE = "res.balance_kmax_below_one"
    CLOSED_BY_HYPOTHESIS = "res.balance_closed_by_hypothesis"
    OPENED_BY_HYPOTHESIS = "res.balance_opened_by_hypothesis"
    OTHER_FILL_NO_PERIOD = "res.balance_other_fill_no_period"


class NoteCode(StrEnum):
    """Las notas del balance: ``SLACK`` (con el K vigente el estéril cabe con una holgura, con el K máximo) y de dónde sale el K de una unidad (``K_FROM_VERSION``, ``K_FROM_PROJECT``; RF-011-21)."""

    SLACK = "res.balance_slack"
    K_FROM_VERSION = "res.balance_k_from_version"
    K_FROM_PROJECT = "res.balance_k_from_project"


# --- Ayudantes de validación ---------------------------------------------------------------------------------------------


def _text(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{what} es un texto, no {value!r}")
    return value


def _label(value: object, what: str) -> str:
    """El texto ``value`` sin los espacios de los extremos; :class:`ValueError` si está en blanco."""
    text = _text(value, what).strip()
    if not text:
        raise ValueError(f"{what} no puede estar en blanco")
    return text


def _real(value: object, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{what} es un número real, no {value!r}")
    found = float(value)
    if not math.isfinite(found):
        raise ValueError(f"{what} {value!r} no es finito")
    return found


def _optional_real(value: object, what: str) -> float | None:
    return None if value is None else _real(value, what)


def _non_negative(value: object, what: str) -> float:
    found = _real(value, what)
    if found < 0.0:
        raise ValueError(f"{what} es un número finito ≥ 0, no {value!r}")
    return found


def _optional_non_negative(value: object, what: str) -> float | None:
    return None if value is None else _non_negative(value, what)


def _int(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, numbers.Integral):
        raise TypeError(f"{what} es un número entero, no {value!r}")
    return int(value)


def _choice(value: object, choices: Sequence[str], what: str) -> str:
    text = _text(value, what)
    if text not in choices:
        raise ValueError(f"{what} es uno de {', '.join(choices)}, no {value!r}")
    return text


def _tuple_of(items: object, kind: type | tuple[type, ...], what: str) -> tuple[Any, ...]:
    if isinstance(items, (str, bytes)):
        raise TypeError(f"{what} es una lista, no {items!r}")
    chosen = tuple(items)  # type: ignore[call-overload]
    for item in chosen:
        if not isinstance(item, kind):
            raise TypeError(f"{what}: {item!r} no es un {kind.__name__ if isinstance(kind, type) else kind}")
    return chosen


def _unique(codes: Iterable[str], what: str) -> None:
    seen: set[str] = set()
    for code in codes:
        if code in seen:
            raise ValueError(f"{what} se repite: {code!r}")
        seen.add(code)


def _close(first: float, second: float, scale: float = 1.0) -> bool:
    """Si ``first`` y ``second`` son iguales a ≤ 10⁻⁹ relativo (respecto de ``scale`` y de ellos)."""
    return abs(first - second) <= _EPS * max(1.0, abs(first), abs(second), abs(scale))


def is_entity_code(value: object) -> bool:
    """Si ``value`` es el código de una entidad de diseño (``PLT-001``: de 2 a 5 letras mayúsculas, un guion y al menos tres cifras)."""
    return isinstance(value, str) and _ENTITY_CODE.fullmatch(value) is not None


def is_dump_code(value: object) -> bool:
    """Si ``value`` es el código de un destino del estéril (``DMP-001``). ``reserves`` no importa ``design.params`` (P-2, ADR-0035): el prefijo está escrito aquí y una prueba lo cruza con el de ``design``."""
    return isinstance(value, str) and _DUMP_CODE.fullmatch(value) is not None


def _dump_code(value: object, what: str) -> str:
    code = _text(value, what)
    if not is_dump_code(code):
        raise ValueError(f"{what} {value!r} no es el código de un destino (DMP-001)")
    return code


def _entity_code(value: object, what: str) -> str:
    code = _text(value, what)
    if not is_entity_code(code):
        raise ValueError(f"{what} {value!r} no es el código de una entidad (PLT-001)")
    return code


def element_code(kind: str, name: str, taken: Iterable[str]) -> str:
    """El código de un periodo nuevo (D-18; ``kind``: ``period``): su nombre en ASCII y en minúsculas, sin tildes y con «_» en lugar de lo demás (``Mes 1`` → ``mes_1``), con ``period`` delante si no
    empieza por una letra (``1-5`` → ``period_1_5``), de como mucho 32 caracteres, y ``_2``, ``_3``… si ya está en ``taken``. **El código de un periodo existente no se reutiliza ni cambia**."""
    if kind != "period":
        raise ValueError(f"«{kind}» no es un elemento del plan del balance: es un period")
    return constraint_code(_text(name, "el nombre de un periodo"), set(taken), prefix="period")


class BalancePlanError(ResError):
    """``res.balplan_invalid``: la estructura del plan del balance no vale; ``problems`` es la lista (:class:`~reserves.plan_model.Problem`) y el valor del error, cuántos problemas hay."""

    def __init__(self, plan: str, found: Sequence[Problem]) -> None:
        found = tuple(found)
        super().__init__("res.balplan_invalid", obj=f"Plan del balance «{plan}»", field="plan", value=len(found), plan=plan, problems="; ".join(problem.text() for problem in found))
        self.problems = found


# --- Los elementos del plan --------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Period:
    """Un periodo del balance (RF-031-15): su ``code`` inmutable, su ``name``, la ``source`` de su estéril (``""``: sin declarar; lo dice quien prepara el cálculo, ``res.balance_source_missing``) y su
    ``kind`` de fuente (:data:`PERIOD_SOURCES`: ``units``, el nombre de una cubicación por unidades; ``advances``, el nombre del plan de avances de la 022, cuyo periodo **de código igual** da el estéril). El
    orden de los periodos es el del plan."""

    code: str
    name: str
    source: str = ""
    kind: str = "units"

    def __post_init__(self) -> None:
        _text(self.code, "el código de un periodo")
        _text(self.name, "el nombre de un periodo")
        object.__setattr__(self, "source", _text(self.source, "la fuente de un periodo").strip())
        object.__setattr__(self, "kind", _choice(self.kind, PERIOD_SOURCES, "la clase de fuente de un periodo"))

    def renamed(self, name: str) -> Period:
        """El mismo periodo con otro nombre: el código no cambia."""
        return replace(self, name=name)

    @property
    def is_advances(self) -> bool:
        """Si su estéril sale del plan de avances de la 022."""
        return self.kind == "advances"

    @property
    def shown(self) -> str:
        """El nombre para una persona: el nombre o, si está vacío, el código."""
        return self.name.strip() or self.code


@dataclass(frozen=True, slots=True)
class Opening:
    """Un destino **abierto** en un periodo (RF-031-15): el ``period`` (su código) y el ``dump`` (``DMP-001``). Un destino cerrado en un periodo no recibe estéril en él."""

    period: str
    dump: str

    def __post_init__(self) -> None:
        _text(self.period, "el periodo de una apertura")
        _text(self.dump, "el destino de una apertura")


@dataclass(frozen=True, slots=True)
class Adjustment:
    """Los ajustes declarados de un periodo (RF-031-09, H-21): el ``period`` (su código), los excedentes de las compensaciones (``surplus_m3``) y la re-excavación interna (``reexcavation_m3``), ambos
    en m³ y **sumando a lo que hay que colocar** (``None``: sin declarar; no cuenta y el cálculo lo dice, ``res.balance_adjust_missing``). Los valores son parámetros de versión
    (``res.balance.{b}.adj.{p}.*``) y la existencia de este elemento (la fila de ``res_balplan_adj``), la estructura: **un periodo que no lo tiene no declara ajustes** y no avisa."""

    period: str
    surplus_m3: float | None = None
    reexcavation_m3: float | None = None

    def __post_init__(self) -> None:
        _text(self.period, "el periodo de unos ajustes")
        for attr in ("surplus_m3", "reexcavation_m3"):
            object.__setattr__(self, attr, _optional_real(getattr(self, attr), f"«{attr}» de los ajustes de «{self.period}»"))

    def value(self, param: BalanceParam | str) -> float | None:
        """El valor del ajuste ``param`` (``surplus_m3`` o ``reexcavation_m3``)."""
        return getattr(self, BalanceParam(param).value)  # type: ignore[no-any-return]


@dataclass(frozen=True, slots=True)
class FillUse:
    """El uso del material que hace otra entidad de relleno (RF-031-09, H-5): la ``entity`` (su código, ``PLT-001``) y el ``period`` (su código) al que cuenta lo que coloca (``""``: sin periodo; cuenta solo
    en el total del plan y lo avisa ``res.balance_other_fill_no_period``). **Resta antes de colocar en los destinos.** Una entidad cuenta en un solo periodo."""

    entity: str
    period: str = ""

    def __post_init__(self) -> None:
        _text(self.entity, "la entidad de un uso")
        _text(self.period, "el periodo de un uso")


def _put(items: Sequence[Any], item: Any, key: Any) -> tuple[Any, ...]:
    """``items`` con ``item`` en lugar del de su clave o, si no hay, al final."""
    found = [item if key(other) == key(item) else other for other in items]
    if all(key(other) != key(item) for other in items):
        found.append(item)
    return tuple(found)


@dataclass(frozen=True, slots=True)
class BalancePlan:
    """Un plan del balance (RF-031-15; plan 031 §5.2.2): su ``code`` inmutable (``[a-z][a-z0-9_]*``), su ``name`` y, en su orden, sus ``periods``, los destinos abiertos en cada uno
    (``openings``), los periodos que declaran ajustes (``adjustments``) y las entidades de relleno asignadas a un periodo (``uses``). **Ningún valor por defecto**: lo que no se declara es ``None``. Un código
    mal escrito, un destino que no es un destino o un elemento de un periodo que no existe **no** se rechaza al construir (lo dice :meth:`problems`); un tipo que no es el suyo, sí (:class:`TypeError`)."""

    code: str
    name: str
    periods: tuple[Period, ...] = ()
    openings: tuple[Opening, ...] = ()
    adjustments: tuple[Adjustment, ...] = ()
    uses: tuple[FillUse, ...] = ()

    def __post_init__(self) -> None:
        _text(self.code, "el código de un plan del balance")
        _text(self.name, "el nombre de un plan del balance")
        object.__setattr__(self, "periods", _tuple_of(self.periods, Period, "los periodos de un plan del balance"))
        object.__setattr__(self, "openings", _tuple_of(self.openings, Opening, "las aperturas de un plan del balance"))
        object.__setattr__(self, "adjustments", _tuple_of(self.adjustments, Adjustment, "los ajustes de un plan del balance"))
        object.__setattr__(self, "uses", _tuple_of(self.uses, FillUse, "los usos de un plan del balance"))

    # --- Lo derivado ---------------------------------------------------------------------------------------------------------

    @property
    def shown(self) -> str:
        """El nombre para una persona: el nombre o, si está vacío, el código."""
        return self.name.strip() or self.code

    @property
    def dumps(self) -> tuple[str, ...]:
        """Los destinos abiertos en algún periodo, sin repetir y en el orden en que se abren."""
        return tuple(dict.fromkeys(item.dump for item in self.openings))

    def period(self, code: str) -> Period:
        """El periodo de código ``code``; :class:`KeyError` si no está."""
        for item in self.periods:
            if item.code == code:
                return item
        raise KeyError(f"el plan del balance no tiene el periodo «{code}»")

    def opened_in(self, period: str) -> tuple[str, ...]:
        """Los destinos abiertos en el periodo ``period`` (su código), en el orden en que se abrieron; vacío si no hay o el periodo no existe."""
        return tuple(item.dump for item in self.openings if item.period == period)

    def adjustment(self, period: str) -> Adjustment | None:
        """Los ajustes del periodo ``period``, o ``None`` si no declara."""
        return next((item for item in self.adjustments if item.period == period), None)

    def use(self, entity: str) -> FillUse | None:
        """El uso de la entidad ``entity``, o ``None`` si no está en los usos."""
        return next((item for item in self.uses if item.entity == entity), None)

    def new_code(self, name: str) -> str:
        """El código de un periodo **nuevo** de nombre ``name`` (:func:`element_code`), distinto de los de los periodos del plan."""
        return element_code("period", name, (item.code for item in self.periods))

    # --- Cambiar un elemento: por código (el código no cambia) ---------------------------------------------------------------

    def renamed(self, name: str) -> BalancePlan:
        """El mismo plan con otro nombre: el código (y con él sus parámetros) no cambia."""
        return replace(self, name=name)

    def with_period(self, period: Period) -> BalancePlan:
        """El plan con ``period``: sustituye al de su código o, si no hay, se añade al final."""
        return replace(self, periods=_put(self.periods, period, lambda item: item.code))

    def without_period(self, code: str) -> BalancePlan:
        """El plan sin el periodo ``code``, **con** lo que dependía de él: sus aperturas y sus ajustes; las entidades que se le asignaban quedan **sin periodo** (cuentan solo en el total del plan, H-5).
        :class:`KeyError` si no está."""
        self.period(code)
        uses = tuple(replace(item, period="") if item.period == code else item for item in self.uses)
        return replace(self, periods=tuple(item for item in self.periods if item.code != code), openings=tuple(item for item in self.openings if item.period != code),
                       adjustments=tuple(item for item in self.adjustments if item.period != code), uses=uses)

    def with_opening(self, period: str, dump: str) -> BalancePlan:
        """El plan con el destino ``dump`` abierto en el periodo ``period``; si ya lo estaba, no cambia."""
        opening = Opening(period, dump)
        return self if opening in self.openings else replace(self, openings=(*self.openings, opening))

    def without_opening(self, period: str, dump: str) -> BalancePlan:
        """El plan sin el destino ``dump`` abierto en el periodo ``period``; si no lo estaba, no cambia."""
        return replace(self, openings=tuple(item for item in self.openings if item != Opening(period, dump)))

    def with_adjustment(self, adjustment: Adjustment) -> BalancePlan:
        """El plan con ``adjustment``: sustituye al de su periodo o, si no hay, se añade al final."""
        return replace(self, adjustments=_put(self.adjustments, adjustment, lambda item: item.period))

    def without_adjustment(self, period: str) -> BalancePlan:
        """El plan sin los ajustes del periodo ``period``."""
        return replace(self, adjustments=tuple(item for item in self.adjustments if item.period != period))

    def with_use(self, use: FillUse) -> BalancePlan:
        """El plan con ``use``: sustituye al de su entidad o, si no hay, se añade al final."""
        return replace(self, uses=_put(self.uses, use, lambda item: item.entity))

    def without_use(self, entity: str) -> BalancePlan:
        """El plan sin el uso de la entidad ``entity``."""
        return replace(self, uses=tuple(item for item in self.uses if item.entity != entity))

    # --- Los valores como parámetros -----------------------------------------------------------------------------------------

    def values(self) -> dict[str, float | None]:
        """Cada ajuste de cada periodo que declara ajustes por su clave (``res.balance.{b}.adj.{p}.surplus_m3`` y ``…reexcavation_m3``) con su valor o ``None`` (sin declarar): lo que guarda
        :func:`reserves.balance_plan_store.edit_balance` y lo que :meth:`from_values` vuelve a leer."""
        found: dict[str, float | None] = {}
        for item in self.adjustments:
            for param in BalanceParam:
                found[balance_key(self.code, item.period, param)] = item.value(param)
        return found

    @classmethod
    def from_values(cls, code: str, name: str, periods: Sequence[tuple[str, str, str, str]], openings: Sequence[tuple[str, str]], adjustments: Sequence[str], uses: Sequence[tuple[str, str]],
                    values: Mapping[str, Any]) -> BalancePlan:
        """El plan que dicen la estructura guardada —``periods`` ``(código, nombre, fuente, clase)``, ``openings`` ``(periodo, destino)``, ``adjustments`` los códigos de los periodos que declaran y ``uses``
        ``(entidad, periodo)``, en su orden— y los valores ``values`` por clave (lo que no está, o es ``None``, queda sin declarar)."""
        built = tuple(Adjustment(period, **{param.value: values.get(balance_key(code, period, param)) for param in BalanceParam}) for period in adjustments)
        return cls(code, name, tuple(Period(*item) for item in periods), tuple(Opening(*item) for item in openings), built, tuple(FillUse(*item) for item in uses))

    # --- Comprobar ---------------------------------------------------------------------------------------------------------

    def problems(self) -> tuple[Problem, ...]:
        """Lo que hace inválida la **estructura** del plan, como lista: nombres vacíos o repetidos y códigos que no valen o se repiten (los ``res.plan_*`` de los elementos), una apertura, un ajuste o un
        uso de un periodo que no existe, un destino que no es un destino (``DMP-001``) o una entidad que no es una entidad, un destino abierto dos veces en un periodo, un periodo que declara dos veces sus
        ajustes y una entidad dos veces en los usos. No mira los rangos de los valores (son de :meth:`validate`)."""
        found: list[Problem] = []
        if not self.name.strip():
            found.append(Problem("res.plan_name_empty", self.code))
        if _CODE.fullmatch(self.code) is None:
            found.append(Problem("res.plan_code_invalid", self.shown, {"code": self.code}))
        found.extend(_identities(self.periods))
        known = {item.code for item in self.periods}
        seen_openings: set[tuple[str, str]] = set()
        for opening in self.openings:
            if not is_dump_code(opening.dump):
                found.append(Problem("res.balplan_dump_code", opening.dump))
            if opening.period not in known:
                found.append(Problem("res.balplan_opening_period_unknown", opening.dump, {"code": opening.period}))
            if (opening.period, opening.dump) in seen_openings:
                found.append(Problem("res.balplan_opening_repeated", opening.dump, {"code": opening.period}))
            seen_openings.add((opening.period, opening.dump))
        seen_adjustments: set[str] = set()
        for adjustment in self.adjustments:
            if adjustment.period not in known:
                found.append(Problem("res.balplan_adjust_period_unknown", adjustment.period, {"code": adjustment.period}))
            if adjustment.period in seen_adjustments:
                found.append(Problem("res.balplan_adjust_repeated", adjustment.period, {"code": adjustment.period}))
            seen_adjustments.add(adjustment.period)
        seen_uses: set[str] = set()
        for use in self.uses:
            if not is_entity_code(use.entity):
                found.append(Problem("res.balplan_entity_code", use.entity))
            if use.period and use.period not in known:
                found.append(Problem("res.balplan_use_period_unknown", use.entity, {"code": use.period}))
            if use.entity in seen_uses:
                found.append(Problem("res.balplan_use_repeated", use.entity))
            seen_uses.add(use.entity)
        return tuple(found)

    def validate(self) -> None:
        """Comprueba el plan **antes de guardarlo** (RF-031-15), en este orden, y se detiene en el primer rechazo, sin guardar nada: la estructura (:class:`BalancePlanError`, ``res.balplan_invalid`` con
        toda la lista) y cada valor declarado con su rango (:class:`~core.params.ParamError`, con la clave y el rango: un excedente o una re-excavación negativos)."""
        found = self.problems()
        if found:
            raise BalancePlanError(self.shown, found)
        for key, value in self.values().items():
            if value is not None:
                check_balance_value(key, value)


# --- Lo que lee el cálculo (§5.3.1) --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PeriodVolumes:
    """El estéril in situ de un periodo (RF-031-09; A8): el ``period`` (su código) y los ``units`` (código de la unidad estéril → m³ in situ, ≥ 0) de su cubicación por unidades o de su periodo del plan
    de avances; solo lectura."""

    period: str
    units: Mapping[str, float]

    def __post_init__(self) -> None:
        object.__setattr__(self, "period", _label(self.period, "el periodo de unos volúmenes"))
        found = {_label(unit, "la unidad de unos volúmenes"): _non_negative(value, f"el volumen de la unidad «{unit}»") for unit, value in dict(self.units).items()}
        object.__setattr__(self, "units", MappingProxyType(found))

    @property
    def total_m3(self) -> float:
        """El volumen in situ del periodo (m³)."""
        return math.fsum(self.units.values())


@dataclass(frozen=True, slots=True)
class OtherFill:
    """Lo que coloca otra entidad de relleno (RF-031-09, H-5; A8): la ``entity`` (su código), su ``volume_m3`` (m³ ≥ 0; la cifra de relleno que da su operación), el ``period`` (su código; ``""``: sin periodo,
    cuenta solo en el total del plan) y la ``figure`` (la clave de la cifra de donde sale, ``des.plat_fill_m3``: su procedencia)."""

    entity: str
    volume_m3: float
    period: str = ""
    figure: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "entity", _entity_code(self.entity, "la entidad de un relleno"))
        object.__setattr__(self, "volume_m3", _non_negative(self.volume_m3, "el volumen de un relleno"))
        object.__setattr__(self, "period", _text(self.period, "el periodo de un relleno").strip())
        object.__setattr__(self, "figure", _text(self.figure, "la cifra de un relleno").strip())


@dataclass(frozen=True, slots=True)
class DumpCapacity:
    """La capacidad de un destino tal como la lee el balance **por su papel** (``dump_capacity``; P-2): el ``dump`` (su código), su ``name``, su ``priority`` (entero; **1 se rellena primero**, H-8) y la
    capacidad: la máxima de una escombrera exterior (``capacity_m3``) **o**, en un relleno de hueco, la de cada periodo (``by_period``: periodo → m³ **al final del periodo**, H-7; 0 antes de excavar).
    Una de las dos, nunca las dos."""

    dump: str
    name: str
    priority: int
    capacity_m3: float | None = None
    by_period: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "dump", _dump_code(self.dump, "el destino de una capacidad"))
        object.__setattr__(self, "name", _label(self.name, "el nombre de un destino"))
        object.__setattr__(self, "priority", _int(self.priority, "la prioridad de un destino"))
        object.__setattr__(self, "capacity_m3", _optional_non_negative(self.capacity_m3, f"la capacidad del destino «{self.dump}»"))
        by_period = {_label(period, "el periodo de una capacidad"): _non_negative(value, f"la capacidad del destino «{self.dump}» en «{period}»") for period, value in dict(self.by_period).items()}
        if (self.capacity_m3 is None) == (not by_period):
            raise ValueError(f"el destino «{self.dump}» lleva su capacidad máxima (una escombrera exterior) o la de cada periodo (un relleno de hueco), no las dos ni ninguna")
        object.__setattr__(self, "by_period", MappingProxyType(by_period))

    @property
    def is_hole(self) -> bool:
        """Si es un relleno de hueco (capacidad por periodo)."""
        return bool(self.by_period)

    def capacity_at(self, period: str) -> float:
        """La capacidad (m³) con que cuenta el destino en el periodo ``period``: la máxima, o la de ese periodo en un hueco; :class:`KeyError` si es un hueco sin ese periodo."""
        if not self.by_period:
            assert self.capacity_m3 is not None
            return self.capacity_m3
        if period not in self.by_period:
            raise KeyError(f"el destino «{self.dump}» no tiene capacidad en el periodo «{period}»")
        return self.by_period[period]


@dataclass(frozen=True, slots=True, eq=False)
class BalanceJob:
    """Lo que necesita calcular un balance, ya leído y **sin nada del proyecto** (plan 031 §5.3.1; lo que ``AdvanceJob`` a la 022): el ``plan`` (:class:`BalancePlan`), el estéril in situ de cada periodo
    (``volumes``: :class:`PeriodVolumes`), la columna de materiales (``column``), los ``params`` de la 011 por clave **ya resueltos** versión → proyecto (K y porcentajes: ni uno propio, D-2; el peso lo
    calcula ``volumes.tonnage_outputs``), de dónde sale cada uno (``k_origin``: clave → ``version`` o ``project``; RF-011-21), lo colocado por las demás entidades de relleno (``others``) y la
    capacidad de cada destino abierto (``capacities``).

    **No lleva** ruta de fichero, conexión, proyecto ni versión: se calcula sin proyecto y se reproduce con el mismo resultado. :class:`TypeError` o :class:`ValueError` (errores del programa: la preparación
    rechazó antes, con su causa) si un tipo no es el suyo, un periodo con volumen no es del plan, un periodo o un destino se repite o el origen de un K no es la versión ni el proyecto."""

    plan: BalancePlan
    volumes: tuple[PeriodVolumes, ...]
    column: MaterialColumn
    params: Mapping[str, Any] = field(default_factory=dict)
    k_origin: Mapping[str, str] = field(default_factory=dict)
    others: tuple[OtherFill, ...] = ()
    capacities: tuple[DumpCapacity, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.plan, BalancePlan):
            raise TypeError(f"el plan de un cálculo es un BalancePlan, no {self.plan!r}")
        if not isinstance(self.column, MaterialColumn):
            raise TypeError(f"la columna de un cálculo es una MaterialColumn, no {self.column!r}")
        object.__setattr__(self, "volumes", _tuple_of(self.volumes, PeriodVolumes, "los volúmenes de un cálculo"))
        _unique((item.period for item in self.volumes), "el periodo de los volúmenes")
        known = {item.code for item in self.plan.periods}
        for item in self.volumes:
            if item.period not in known:
                raise ValueError(f"los volúmenes del periodo «{item.period}» no son de un periodo del plan del balance «{self.plan.code}»")
        object.__setattr__(self, "params", MappingProxyType(dict(self.params)))
        origin = {_text(key, "la clave de un parámetro"): _choice(value, K_SOURCES, f"el origen de «{key}»") for key, value in dict(self.k_origin).items()}
        object.__setattr__(self, "k_origin", MappingProxyType(origin))
        object.__setattr__(self, "others", _tuple_of(self.others, OtherFill, "las demás entidades de relleno de un cálculo"))
        object.__setattr__(self, "capacities", _tuple_of(self.capacities, DumpCapacity, "las capacidades de un cálculo"))
        _unique((item.dump for item in self.capacities), "el destino de las capacidades")

    def volume(self, period: str) -> PeriodVolumes | None:
        """El estéril in situ del periodo ``period``, o ``None`` si no lo tiene."""
        return next((item for item in self.volumes if item.period == period), None)

    def capacity(self, dump: str) -> DumpCapacity:
        """La capacidad del destino ``dump``; :class:`KeyError` si no está."""
        for item in self.capacities:
            if item.dump == dump:
                return item
        raise KeyError(f"el cálculo no tiene la capacidad del destino «{dump}»")


# --- Los términos (A8) ----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UnitTerm:
    """El estéril de una unidad en un periodo (RF-031-09, 10; A8): la ``unit``, su volumen in situ (``insitu_m3``), el K con que se esponjó (``k``; ``None`` si es suelta o no lo tiene), el volumen
    esponjado (``swollen_m3``) y de dónde sale el K (``k_source``: ``version``, ``project`` o ``""``). Una unidad **suelta** (``loose``) no se esponja y cuenta tal cual (``k`` ``None``,
    ``swollen_m3 == insitu_m3``); una unidad **sin K** (``swollen_m3`` ``None``) deja el balance sin esponjado ni diferencia y **nunca se supone un K**."""

    unit: str
    insitu_m3: float
    k: float | None = None
    swollen_m3: float | None = None
    loose: bool = False
    k_source: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "unit", _label(self.unit, "la unidad de unos términos"))
        object.__setattr__(self, "insitu_m3", _non_negative(self.insitu_m3, f"el volumen in situ de «{self.unit}»"))
        k = _optional_real(self.k, f"el K de «{self.unit}»")
        if k is not None and k <= 0.0:
            raise ValueError(f"el K de «{self.unit}» es un número finito > 0, no {self.k!r}")
        object.__setattr__(self, "k", k)
        object.__setattr__(self, "swollen_m3", _optional_non_negative(self.swollen_m3, f"el volumen esponjado de «{self.unit}»"))
        if not isinstance(self.loose, bool):
            raise TypeError("«loose» de una unidad es verdadero o falso")
        if self.loose and self.k is not None:
            raise ValueError(f"la unidad suelta «{self.unit}» no se esponja: no lleva K")
        object.__setattr__(self, "k_source", _choice(self.k_source, ("", *K_SOURCES), f"el origen del K de «{self.unit}»"))

    @property
    def missing(self) -> bool:
        """Si **falta** el K: sin esponjado."""
        return self.swollen_m3 is None


@dataclass(frozen=True, slots=True)
class PeriodTerms:
    """Los términos de un periodo (RF-031-09; A8): el ``period``, sus ``units`` (:class:`UnitTerm`), los excedentes (``surplus_m3``) y la re-excavación (``reexcavation_m3``) declarados (0 si no se
    declaran; ``adjust_missing`` nombra los que **no** se declararon pero su periodo declara ajustes: no cuentan) y lo colocado por las demás entidades de relleno asignadas al periodo (``others``).
    **Disponible** = esponjado + excedentes + re-excavación; ``None`` si a una unidad le falta el K."""

    period: str
    units: tuple[UnitTerm, ...] = ()
    surplus_m3: float = 0.0
    reexcavation_m3: float = 0.0
    others: tuple[OtherFill, ...] = ()
    adjust_missing: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "period", _label(self.period, "el periodo de unos términos"))
        object.__setattr__(self, "units", _tuple_of(self.units, UnitTerm, "las unidades de unos términos"))
        object.__setattr__(self, "surplus_m3", _non_negative(self.surplus_m3, "los excedentes de unos términos"))
        object.__setattr__(self, "reexcavation_m3", _non_negative(self.reexcavation_m3, "la re-excavación de unos términos"))
        object.__setattr__(self, "others", _tuple_of(self.others, OtherFill, "las demás entidades de relleno de unos términos"))
        object.__setattr__(self, "adjust_missing", tuple(_choice(item, [param.value for param in BalanceParam], "un ajuste sin declarar") for item in self.adjust_missing))

    @property
    def insitu_m3(self) -> float:
        """El estéril in situ del periodo (m³)."""
        return math.fsum(item.insitu_m3 for item in self.units)

    @property
    def missing_units(self) -> tuple[str, ...]:
        """Las unidades a las que falta el K."""
        return tuple(item.unit for item in self.units if item.missing)

    @property
    def swollen_m3(self) -> float | None:
        """El estéril esponjado del periodo (m³); ``None`` si a una unidad le falta el K (RF-031-10)."""
        if self.missing_units:
            return None
        return math.fsum(item.swollen_m3 for item in self.units if item.swollen_m3 is not None)

    @property
    def other_fill_m3(self) -> float:
        """Lo que colocan las demás entidades de relleno en el periodo (m³)."""
        return math.fsum(item.volume_m3 for item in self.others)

    @property
    def available_m3(self) -> float | None:
        """Lo disponible en el periodo (m³): esponjado + excedentes + re-excavación; ``None`` sin esponjado."""
        swollen = self.swollen_m3
        return None if swollen is None else math.fsum((swollen, self.surplus_m3, self.reexcavation_m3))


@dataclass(frozen=True, slots=True)
class Terms:
    """Los términos del balance (RF-031-09; A8): los de cada periodo, en el orden del plan (``periods``) y lo que colocan las entidades **sin periodo** (``unassigned``: cuenta solo en el total del plan, H-5)."""

    periods: tuple[PeriodTerms, ...]
    unassigned: tuple[OtherFill, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "periods", _tuple_of(self.periods, PeriodTerms, "los términos de un balance"))
        _unique((item.period for item in self.periods), "el periodo de los términos")
        object.__setattr__(self, "unassigned", _tuple_of(self.unassigned, OtherFill, "lo de las entidades sin periodo"))
        for item in self.unassigned:
            if item.period:
                raise ValueError(f"lo que coloca «{item.entity}» es del periodo «{item.period}» y no va entre lo que no tiene periodo")

    def period(self, code: str) -> PeriodTerms:
        """Los términos del periodo ``code``; :class:`KeyError` si no están."""
        for item in self.periods:
            if item.period == code:
                return item
        raise KeyError(f"los términos no tienen el periodo «{code}»")

    @property
    def unassigned_m3(self) -> float:
        """Lo que colocan las entidades sin periodo (m³)."""
        return math.fsum(item.volume_m3 for item in self.unassigned)


# --- La colocación (A9) y la tabla (A11) --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DumpPlacement:
    """Lo colocado en un destino en un periodo (RF-031-11; A9): el ``dump``, el ``period``, su ``priority`` y, en m³, su capacidad (``capacity_m3``: la de la curva; la del periodo en un hueco), la
    **capacidad libre antes** (``free_before_m3``: la capacidad menos lo colocado antes, nunca negativa), lo colocado (``placed_m3``: **nunca más que la libre**), la libre al final (``free_after_m3`` =
    libre antes − colocado) y lo colocado acumulado (``cumulative_m3``). Valores finitos ≥ 0."""

    dump: str
    period: str
    priority: int
    capacity_m3: float
    free_before_m3: float
    placed_m3: float
    free_after_m3: float
    cumulative_m3: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "dump", _dump_code(self.dump, "el destino de una colocación"))
        object.__setattr__(self, "period", _label(self.period, "el periodo de una colocación"))
        object.__setattr__(self, "priority", _int(self.priority, "la prioridad de una colocación"))
        for attr in ("capacity_m3", "free_before_m3", "placed_m3", "free_after_m3", "cumulative_m3"):
            object.__setattr__(self, attr, _non_negative(getattr(self, attr), f"«{attr}» de una colocación"))
        if self.free_before_m3 > self.capacity_m3 and not _close(self.free_before_m3, self.capacity_m3):
            raise ValueError(f"la capacidad libre de «{self.dump}» ({self.free_before_m3!r}) pasa de su capacidad ({self.capacity_m3!r})")
        if self.placed_m3 > self.free_before_m3 and not _close(self.placed_m3, self.free_before_m3):
            raise ValueError(f"en «{self.dump}» se coloca {self.placed_m3!r} m³ y solo hay libre {self.free_before_m3!r}: nunca más que la capacidad (RF-031-11)")
        if not _close(self.free_after_m3, self.free_before_m3 - self.placed_m3):
            raise ValueError(f"la capacidad libre de «{self.dump}» al final ({self.free_after_m3!r}) no es la de antes ({self.free_before_m3!r}) menos lo colocado ({self.placed_m3!r})")
        if self.cumulative_m3 + _EPS * max(1.0, self.cumulative_m3) < self.placed_m3:
            raise ValueError(f"lo colocado acumulado en «{self.dump}» ({self.cumulative_m3!r}) es menos que lo colocado en el periodo ({self.placed_m3!r})")


@dataclass(frozen=True, slots=True)
class PeriodPlacement:
    """La colocación de un periodo (RF-031-11, 16; A9): lo ``available_m3`` (esponjado + excedentes + re-excavación), lo que colocan las demás entidades (``other_fill_m3``), el arrastre que viene
    (``carry_in_m3``), **lo que hay que colocar** (``to_place_m3`` = disponible + arrastre − demás, nunca negativo; si las demás piden más, ``missing_m3`` es lo que **falta**, que no es un déficit de
    capacidad), lo colocado (``placed_m3`` = la suma de los destinos), el arrastre que sigue (``carry_out_m3`` = por colocar − colocado: **el déficit acumulado**), los destinos
    (:class:`DumpPlacement` abiertos en el periodo, por prioridad) y los destinos llenos (``full``)."""

    period: str
    available_m3: float
    other_fill_m3: float
    carry_in_m3: float
    to_place_m3: float
    placed_m3: float
    carry_out_m3: float
    missing_m3: float
    dumps: tuple[DumpPlacement, ...] = ()
    full: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "period", _label(self.period, "el periodo de una colocación"))
        for attr in ("available_m3", "other_fill_m3", "carry_in_m3", "to_place_m3", "placed_m3", "carry_out_m3", "missing_m3"):
            object.__setattr__(self, attr, _non_negative(getattr(self, attr), f"«{attr}» de la colocación de un periodo"))
        object.__setattr__(self, "dumps", _tuple_of(self.dumps, DumpPlacement, "las colocaciones de un periodo"))
        _unique((item.dump for item in self.dumps), "el destino de una colocación")
        for item in self.dumps:
            if item.period != self.period:
                raise ValueError(f"la colocación de «{item.dump}» es del periodo «{item.period}», no de «{self.period}»")
        object.__setattr__(self, "full", tuple(_dump_code(item, "un destino lleno") for item in self.full))
        for code in self.full:
            if code not in {item.dump for item in self.dumps}:
                raise ValueError(f"el destino lleno «{code}» no está en el periodo «{self.period}»")
        if not _close(self.placed_m3, math.fsum(item.placed_m3 for item in self.dumps), self.to_place_m3):
            raise ValueError(f"lo colocado en el periodo «{self.period}» ({self.placed_m3!r}) no es la suma de lo colocado en sus destinos")
        if not _close(self.carry_out_m3, self.to_place_m3 - self.placed_m3, self.to_place_m3):
            raise ValueError(f"el arrastre del periodo «{self.period}» ({self.carry_out_m3!r}) no es lo que había que colocar ({self.to_place_m3!r}) menos lo colocado ({self.placed_m3!r})")

    def dump(self, code: str) -> DumpPlacement:
        """La colocación del destino ``code``; :class:`KeyError` si no está abierto en el periodo."""
        for item in self.dumps:
            if item.dump == code:
                return item
        raise KeyError(f"el destino «{code}» no está abierto en el periodo «{self.period}»")


@dataclass(frozen=True, slots=True)
class Stranded:
    """La capacidad **cerrada sin usar** de un destino (H-6; ``res.bal_stranded_m3``): el ``dump``, el ``period`` en que deja de estar abierto (el último en que lo estuvo) y lo que le queda (``volume_m3``,
    m³ > 0 o 0): no se puede usar en los periodos siguientes."""

    dump: str
    period: str
    volume_m3: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "dump", _dump_code(self.dump, "el destino de una capacidad cerrada"))
        object.__setattr__(self, "period", _label(self.period, "el periodo de una capacidad cerrada"))
        object.__setattr__(self, "volume_m3", _non_negative(self.volume_m3, "la capacidad cerrada sin usar"))


@dataclass(frozen=True, slots=True)
class Placement:
    """La colocación de todo el plan (RF-031-11; A9): la de cada periodo, en el orden del plan (``periods``), y la capacidad cerrada sin usar (``stranded``, H-6, S-3)."""

    periods: tuple[PeriodPlacement, ...]
    stranded: tuple[Stranded, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "periods", _tuple_of(self.periods, PeriodPlacement, "las colocaciones de un balance"))
        _unique((item.period for item in self.periods), "el periodo de la colocación")
        object.__setattr__(self, "stranded", _tuple_of(self.stranded, Stranded, "la capacidad cerrada sin usar"))

    def period(self, code: str) -> PeriodPlacement:
        """La colocación del periodo ``code``; :class:`KeyError` si no está."""
        for item in self.periods:
            if item.period == code:
                return item
        raise KeyError(f"la colocación no tiene el periodo «{code}»")

    @property
    def stranded_m3(self) -> float:
        """La capacidad cerrada sin usar de todos los destinos (m³)."""
        return math.fsum(item.volume_m3 for item in self.stranded)


@dataclass(frozen=True, slots=True)
class BalanceRow:
    """Una fila de la tabla del balance (RF-031-09, 12, 15; A11): un periodo (``cumulative`` falso) o **lo acumulado hasta él** (``cumulative`` verdadero, ``res.bal_*`` con ``until``) con el estéril in
    situ (``insitu_m3``), los excedentes y la re-excavación declarados, lo que colocan las demás entidades (``other_fill_m3``), lo colocado en los destinos (``placed_m3``) y la capacidad libre al final
    (``free_m3``); y, **si hay K de todas las unidades** (si no, ``None``: sin esponjado ni diferencia ni déficit ni K máximo, RF-031-10), el esponjado (``swollen_m3``), la diferencia con signo
    (``diff_m3`` = disponible − colocado), el déficit (``deficit_m3``), la holgura en m³ y en % de la capacidad (``slack_m3``, ``slack_pct``) y el **K máximo admisible** (``kmax``: puede salir menor que 1,
    ni sin esponjar cabe; se da tal cual)."""

    period: str
    cumulative: bool
    insitu_m3: float
    surplus_m3: float
    reexcavation_m3: float
    other_fill_m3: float
    placed_m3: float
    free_m3: float
    swollen_m3: float | None = None
    diff_m3: float | None = None
    deficit_m3: float | None = None
    slack_m3: float | None = None
    slack_pct: float | None = None
    kmax: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "period", _label(self.period, "el periodo de una fila del balance"))
        if not isinstance(self.cumulative, bool):
            raise TypeError("«cumulative» de una fila del balance es verdadero o falso")
        for attr in ("insitu_m3", "surplus_m3", "reexcavation_m3", "other_fill_m3", "placed_m3", "free_m3"):
            object.__setattr__(self, attr, _non_negative(getattr(self, attr), f"«{attr}» de una fila del balance"))
        for attr in ("swollen_m3", "deficit_m3", "slack_m3", "slack_pct"):
            object.__setattr__(self, attr, _optional_non_negative(getattr(self, attr), f"«{attr}» de una fila del balance"))
        for attr in ("diff_m3", "kmax"):
            object.__setattr__(self, attr, _optional_real(getattr(self, attr), f"«{attr}» de una fila del balance"))

    @property
    def key(self) -> tuple[str, bool]:
        """El periodo y si es lo acumulado."""
        return self.period, self.cumulative


@dataclass(frozen=True, slots=True)
class BalanceFinding:
    """Un hallazgo del balance (RF-031-10, 14, 16; ``res.balance_*``): su ``code`` (:class:`FindingCode`, un **aviso**, o :class:`NoteCode`, una **nota**: nunca un error; **no impide crear** ni corrige nada),
    el ``period`` y el ``dump`` (``""``: no es de uno), su cifra (``value``) y los ``values`` de los marcadores de su texto."""

    code: str
    period: str = ""
    dump: str = ""
    value: float | None = None
    values: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        text = _text(self.code, "el código de un hallazgo")
        if text not in {item.value for item in FindingCode} | {item.value for item in NoteCode}:
            raise ValueError(f"«{text}» no es el aviso ni la nota de un hallazgo del balance (res.balance_*)")
        object.__setattr__(self, "code", str(text))
        object.__setattr__(self, "period", _text(self.period, "el periodo de un hallazgo"))
        object.__setattr__(self, "dump", _text(self.dump, "el destino de un hallazgo"))
        object.__setattr__(self, "value", _optional_real(self.value, "la cifra de un hallazgo"))
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))

    @property
    def severity(self) -> str:
        """``warning`` o ``note``."""
        return MESSAGES[self.code].severity

    def text(self, language: str = "es") -> str:
        """El hallazgo en ``language``."""
        return render(self.code, language=language, **self.values)


@dataclass(frozen=True, slots=True)
class HypothesisFinding:
    """La hipótesis que mueve el balance (RF-031-14; A12): el ``parameter`` (por su **nombre**, no por su clave: UI-08; un :class:`~reserves.messages.Named` conserva el inglés), el valor ``previous``, el
    ``new`` y el ``effect_m3`` (la diferencia en m³ al evaluar la colocación con el valor viejo y con el nuevo: lo que el cambio **quita** del déficit, positivo si lo cierra y negativo si lo abre) y el
    sentido (``direction``: ``closed``, de déficit a cierre, u ``opened``, de cierre a déficit); ``key`` es la clave del parámetro (para el historial). Los dos sentidos tienen mensaje
    (``res.balance_closed_by_hypothesis`` y, desde la T16, ``res.balance_opened_by_hypothesis``)."""

    parameter: str
    previous: float
    new: float
    effect_m3: float
    direction: str
    key: str = ""

    def __post_init__(self) -> None:
        if not (isinstance(self.parameter, Named) and self.parameter.strip()):
            object.__setattr__(self, "parameter", _label(self.parameter, "el parámetro de una hipótesis"))
        for attr in ("previous", "new", "effect_m3"):
            object.__setattr__(self, attr, _real(getattr(self, attr), f"«{attr}» de una hipótesis"))
        object.__setattr__(self, "direction", _choice(self.direction, DIRECTIONS, "el sentido de una hipótesis"))
        object.__setattr__(self, "key", _text(self.key, "la clave de una hipótesis").strip())

    @property
    def shift(self) -> Named:
        """Hacia dónde lleva el balance, en los dos idiomas: «de déficit a cierre» o «de cierre a déficit»."""
        if self.direction == "closed":
            return Named("lo lleva de déficit a cierre", "takes it from deficit to closed")
        return Named("lo lleva de cierre a déficit", "takes it from closed to deficit")

    def value_text(self, value: float) -> float:
        """``value`` (el anterior o el nuevo) como se escribe: un K, con su formato (:func:`k_text`; spec 031, T46); un porcentaje, tal cual."""
        return k_text(value, declared=True) if self.key.endswith(".swell") else value

    def finding(self, period: str = "") -> BalanceFinding:
        """El hallazgo (periodo ``period``) con el parámetro, el valor anterior, el nuevo y el efecto: ``res.balance_closed_by_hypothesis`` si cierra el balance y
        ``res.balance_opened_by_hypothesis`` si lo abre. Su cifra es el efecto con signo; en el texto, el efecto es el valor absoluto (1 decimal)."""
        code = FindingCode.CLOSED_BY_HYPOTHESIS if self.direction == "closed" else FindingCode.OPENED_BY_HYPOTHESIS
        return BalanceFinding(code, period, value=self.effect_m3,
                              values={"parameter": self.parameter, "previous": self.value_text(self.previous), "new": self.value_text(self.new), "value": Fixed(abs(self.effect_m3), 1)})


@dataclass(frozen=True, slots=True)
class BalanceTable:
    """El balance de un plan (RF-031-09, 15, 16; A11): sus ``rows`` (por periodo y acumulado; una por periodo y clase), lo colocado por destino y periodo (``placements``), la capacidad cerrada sin usar
    (``stranded``) y los ``findings`` (los avisos y las notas; **el aviso de déficit sale en cuanto el arrastre de un periodo es > 0**, sin esperar al final)."""

    rows: tuple[BalanceRow, ...]
    placements: tuple[DumpPlacement, ...] = ()
    stranded: tuple[Stranded, ...] = ()
    findings: tuple[BalanceFinding, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "rows", _tuple_of(self.rows, BalanceRow, "las filas de un balance"))
        _unique((f"{item.period}/{int(item.cumulative)}" for item in self.rows), "la fila del balance")
        object.__setattr__(self, "placements", _tuple_of(self.placements, DumpPlacement, "las colocaciones de un balance"))
        _unique((f"{item.dump}/{item.period}" for item in self.placements), "la colocación del balance")
        object.__setattr__(self, "stranded", _tuple_of(self.stranded, Stranded, "la capacidad cerrada sin usar"))
        object.__setattr__(self, "findings", _tuple_of(self.findings, BalanceFinding, "los hallazgos de un balance"))

    def row(self, period: str, *, cumulative: bool = False) -> BalanceRow:
        """La fila del periodo ``period`` (o lo acumulado hasta él con ``cumulative``); :class:`KeyError` si no está."""
        for item in self.rows:
            if item.key == (period, cumulative):
                return item
        raise KeyError(f"el balance no tiene la fila {'acumulada hasta' if cumulative else 'del periodo'} «{period}»")

    def placement(self, dump: str, period: str) -> DumpPlacement:
        """Lo colocado en el destino ``dump`` en el periodo ``period``; :class:`KeyError` si no está."""
        for item in self.placements:
            if item.dump == dump and item.period == period:
                return item
        raise KeyError(f"el balance no tiene lo colocado en «{dump}» en «{period}»")

    @property
    def stranded_m3(self) -> float:
        """La capacidad cerrada sin usar de todos los destinos (m³)."""
        return math.fsum(item.volume_m3 for item in self.stranded)
