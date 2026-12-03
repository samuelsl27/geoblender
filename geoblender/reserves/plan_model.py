# SPDX-License-Identifier: GPL-3.0-or-later
"""El modelo del plan de avances (spec 022, T04; HU-022-2; RF-022-08, 09, 10, 12, 14, 15, 18, 20, 21; plan 022 §5.1, §5.2.2, §5.3.1 y §5.4 A7 a A13; ADR-0027, ADR-0034).

**Lo define esta tarea y las demás no lo editan** (T11 a T20 y T29 a T33 lo usan): un plan de avances son **dos cosas**, como la columna de materiales
(:mod:`reserves.materials`) y las rosetas de la 018: su **estructura** (periodos, frentes, rellenos y escombreras, cada uno con su **código inmutable**
``[a-z][a-z0-9_]*``, D-18, su nombre y su orden; la guarda ``reserves.plan_store`` en las tablas ``res_plan*`` del proyecto) y sus **valores** (producción,
duraciones, objetivos, repartos, azimuts…, que son parámetros de versión de ``reserves.params`` con su tipo, su origen y su historial). Aquí viven los dos como
datos puros de Python con numpy (nivel 9); ni una consulta, ni un proyecto, ni una coordenada escrita en una regla.

**El plan** (:class:`Plan`; §5.2.2): código, nombre, fecha de inicio (``AAAA-MM-DD``), producción, magnitud, días del año, tolerancia, retraso, ángulo de transición y
radio de revuelta de la restauración, y sus :class:`Period` (**por duración** en años, **por objetivo** en t o m³, o **el resto**), :class:`Front` (su dominio, sus
fases por nombre; su modo, su azimut de avance, su cota de referencia fijada, su perfil de banco, su superficie final y su capa de arranque por nombre; su reparto
por periodo) y :class:`Fill` (el relleno del hueco o la escombrera que se declara para un periodo, una superficie por nombre). **Nada tiene valor por defecto**
(D-5, D-6, D-7: HIPÓTESIS hasta que una persona lo declara) salvo lo que declara :mod:`reserves.params` (la magnitud ``t``, el 0,5 % y los 365,25 días): un valor sin
declarar es ``None`` y :attr:`Plan.effective_magnitude`, :attr:`Plan.effective_days_per_year` y :attr:`Plan.effective_tolerance_pct` dan el declarado por defecto.

**La magnitud** (D-4): un parámetro tiene una unidad fija, y el plan trabaja en t o en m³; por eso la producción (``production_t`` en t/año y ``production_m3`` en
m³/año) y el objetivo de un periodo (``target_t`` en t y ``target_m3`` en m³) van en **claves separadas**. La magnitud del plan elige cuál se lee
(:meth:`Plan.production`, :meth:`Period.target`) y **la otra ha de estar vacía**: lo que la contradice se rechaza (``res.plan_magnitude_mismatch``).

**Qué se rechaza al guardar** (:meth:`Plan.validate`; **no se calcula ni se guarda** con ello, RF-022-10, RF-022-13): una estructura que no vale (:class:`PlanError`,
``res.plan_invalid`` con la lista de :class:`Problem`: nombres vacíos o repetidos, códigos que no valen o se repiten, un periodo con lo que no le toca, solo el último puede ser
«el resto», un frente sin fases, un reparto o un relleno de un periodo que no existe, una fecha que no es ``AAAA-MM-DD``); un valor fuera de su rango
(:class:`~core.params.ParamError`, con la clave y el rango); **dos frentes con una fase en común** (``res.advance_domains_overlap``, H-8, P-9) y **los repartos de un
periodo que no suman 100 % con dos decimales** (``res.advance_share_sum``, con el periodo y la suma; solo si el plan tiene frentes). Lo que falta para calcular
(producción, fecha, modo…) **no** se rechaza al guardar: lo dice :meth:`Plan.missing` y lo rechaza quien prepara el cálculo (``res.advance_param_missing``, T29).

**Lo que se calcula** (§5.3.1 y A7 a A13): :class:`AdvanceJob` es todo lo que necesita el cálculo, ya leído y **sin nada del proyecto** (para probarlo sin proyecto y
reproducirlo, como ``PitJob`` a la 018); su resultado, :class:`AdvanceOutcome`, es lo que lleva el último paso: las fechas de cada periodo (:class:`PeriodDates`), la
posición, lo alcanzado y el objetivo de cada frente y periodo (:class:`AdvanceResult`), cada paso del MDT con su área y su volumen (:class:`MdtStep`), las
superficies escritas en sus temporales (:class:`AdvanceGrid`) y los hallazgos (:class:`AdvanceFinding`, que nunca corrigen). :class:`FixedAdvance` es el contorno que
la persona fija a mano (RF-022-14); :class:`PhaseDomain` y :class:`FrontInput` son lo leído de las fases y de cada frente; :class:`BenchSpec`, su perfil de banco.
"""

from __future__ import annotations

import datetime
import math
import numbers
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import numpy as np

from ..core.constraints.model import constraint_code
from ..core.content.encoder import ContentDigest
from ..gis.grid import Grid
from .materials import MaterialColumn
from .messages import MESSAGES, ResError, render
from .params import (
    FRONT_MODES,
    MAGNITUDES,
    PERIOD_MODES,
    PLAN_FAMILIES,
    FrontParam,
    PeriodParam,
    PlanParam,
    check_value,
    front_key,
    period_key,
    plan_key,
    ramps_key,
    share_key,
)
from .polygons import Polygon

if TYPE_CHECKING:
    from ..design.pit_guide_front import FrontRamp

__all__ = [
    "FILL_KINDS",
    "GRID_ROLES",
    "MDT_STEPS",
    "REST",
    "SHARE_DECIMALS",
    "SHARE_TOTAL",
    "AdvanceAccess",
    "AdvanceFinding",
    "AdvanceGrid",
    "AdvanceGuide",
    "AdvanceJob",
    "AdvanceOutcome",
    "AdvanceResult",
    "BenchSpec",
    "FixedAdvance",
    "Fill",
    "Front",
    "FrontInput",
    "MdtStep",
    "Period",
    "PeriodAccess",
    "PeriodDates",
    "PhaseDomain",
    "Plan",
    "PlanError",
    "Problem",
    "RoadGroup",
    "element_code",
    "ramp_codes",
]

REST = "rest"
"""El modo de un periodo «el resto» (``PERIOD_MODES``): toma lo que queda hasta agotar los dominios (RF-022-08)."""
FILL_KINDS: tuple[str, ...] = ("fill", "dump")
"""Lo que se declara para un periodo (RF-022-15): el **relleno** del hueco o la **escombrera** (D-3: superficies declaradas, no se diseñan aquí)."""
MDT_STEPS: tuple[str, ...] = ("start", "excavation", "fill", "dump", "restoration")
"""Los pasos de la composición del MDT de un avance, en su orden (A10; RF-022-15): la partida, la excavación, el relleno, la escombrera y la restauración."""
GRID_ROLES: tuple[str, ...] = ("excavation", "surface")
"""Las rejillas que escribe un avance: su excavación (``res_exc_``) y su MDT (``res_mdt_``)."""
SHARE_TOTAL = 100.0
"""Lo que han de sumar los repartos de un periodo (%; RF-022-10)."""
SHARE_DECIMALS = 2
"""Los decimales con que se comparan: «con dos decimales» (RF-022-10)."""

_CODE = re.compile(r"[a-z][a-z0-9_]*")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_KIND_PREFIX = {"period": "period", "front": "front", "fill": "fill"}


# --- Lo genérico -----------------------------------------------------------------------------------------------------------


def ramp_codes(value: object) -> tuple[str, ...]:
    """Los códigos de las rampas por guía de un avance (spec 032, T31) del valor de ``res.plan.{p}.ramps.{f}.{i}``: un texto con los códigos separados por comas, en su
    orden y sin repetir (``None`` o vacío: ninguno). :class:`TypeError` si no es un texto (un error del programa)."""
    if value is None:
        return ()
    if not isinstance(value, str):
        raise TypeError(f"las rampas de un avance son un texto con sus códigos separados por comas, no {value!r}")
    return tuple(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))


def _text(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{what} es un texto, no {value!r}")
    return value


def _optional_text(value: object, what: str) -> str | None:
    return None if value is None else _text(value, what)


def _optional_real(value: object, what: str) -> float | None:
    """``None`` o un número real finito como ``float`` (un error del programa si no lo es: lo que el rango de un valor no admite lo dice ``Plan.validate``)."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{what} es un número real, no {value!r}")
    found = float(value)
    if not math.isfinite(found):
        raise ValueError(f"{what} {value!r} no es finito")
    return found


def _real(value: object, what: str) -> float:
    found = _optional_real(value, what)
    if found is None:
        raise TypeError(f"{what} es un número real, no None")
    return found


def _non_negative(value: object, what: str) -> float:
    found = _real(value, what)
    if found < 0.0:
        raise ValueError(f"{what} es un número finito ≥ 0, no {value!r}")
    return found


def _tuple_of(items: object, kind: type | tuple[type, ...], what: str) -> tuple[Any, ...]:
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


def _readonly(value: object, shape: tuple[int, ...], dtype: type, what: str) -> np.ndarray:
    """``value`` como array de ``dtype`` y ``shape``, **de solo lectura** (no copia si ya lo es); :class:`ValueError` si la forma no es la de la rejilla."""
    array = np.asarray(value, dtype=dtype)
    if array.shape != shape:
        raise ValueError(f"{what} es de la forma {array.shape}, no de la de la rejilla {shape}")
    if array.flags.writeable:
        array = array.copy()
        array.flags.writeable = False
    return array


def element_code(kind: str, name: str, taken: Iterable[str]) -> str:
    """El código de un periodo, un frente o un relleno nuevo (D-18; ``kind``: ``period``, ``front`` o ``fill``): su nombre en ASCII y en minúsculas, sin tildes y con
    «_» en lugar de lo demás (``Frente oeste`` → ``frente_oeste``), con el tipo delante si no empieza por una letra (``1-5`` → ``period_1_5``), de como mucho 32
    caracteres, y ``_2``, ``_3``… si ya está en ``taken``. **El código de un elemento existente no se reutiliza ni cambia** (se renombra el nombre)."""
    if kind not in _KIND_PREFIX:
        raise ValueError(f"«{kind}» no es un elemento del plan: es uno de {', '.join(_KIND_PREFIX)}")
    return constraint_code(_text(name, "el nombre de un elemento"), set(taken), prefix=_KIND_PREFIX[kind])


@dataclass(frozen=True, slots=True)
class Problem:
    """Un problema de la estructura de un plan: su código de nota (``res.plan_*``), el elemento (su código o su nombre) y lo demás que dice la nota (``values``)."""

    code: str
    item: str = ""
    values: Mapping[str, object] = field(default_factory=dict)

    def text(self, language: str = "es") -> str:
        """El problema como un elemento de la lista de ``res.plan_invalid``."""
        return render(self.code, language=language, item=self.item, **self.values)


class PlanError(ResError):
    """``res.plan_invalid``: la estructura del plan no vale; ``problems`` es la lista (:class:`Problem`) y el valor del error, cuántos problemas hay."""

    def __init__(self, plan: str, found: Sequence[Problem]) -> None:
        found = tuple(found)
        super().__init__("res.plan_invalid", obj=f"Plan de avances «{plan}»", field="plan", value=len(found), plan=plan,
                         problems="; ".join(problem.text() for problem in found))
        self.problems = found


# --- Los elementos del plan --------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Period:
    """Un periodo (RF-022-08): su ``code`` inmutable, su ``name``, su ``mode`` (``years``: «por duración», con ``years``; ``target``: «por objetivo», con el objetivo
    de la magnitud del plan, ``target_t`` o ``target_m3``; ``rest``: «el resto», sin ningún valor; ``None``: sin declarar) y sus valores (``None``: sin declarar).
    La fecha de fin y la duración son CALCULADAS (:class:`PeriodDates`), nunca un valor del periodo. Un modo desconocido es un error del programa."""

    code: str
    name: str
    mode: str | None = None
    years: float | None = None
    target_t: float | None = None
    target_m3: float | None = None

    def __post_init__(self) -> None:
        _text(self.code, "el código de un periodo")
        _text(self.name, "el nombre de un periodo")
        if self.mode is not None and self.mode not in PERIOD_MODES:
            raise ValueError(f"el modo de un periodo es uno de {', '.join(PERIOD_MODES)}, no {self.mode!r}")
        for attr in ("years", "target_t", "target_m3"):
            object.__setattr__(self, attr, _optional_real(getattr(self, attr), f"«{attr}» del periodo «{self.code}»"))

    def renamed(self, name: str) -> Period:
        """El mismo periodo con otro nombre: el código (y con él sus parámetros) no cambia."""
        return replace(self, name=name)

    @property
    def is_rest(self) -> bool:
        """Si es «el resto»."""
        return self.mode == REST

    @property
    def shown(self) -> str:
        """El nombre para una persona: el nombre o, si está vacío, el código."""
        return self.name.strip() or self.code

    def target(self, magnitude: str) -> float | None:
        """El objetivo en la magnitud ``magnitude`` (``t`` o ``m3``; ``None``: sin declarar)."""
        return self.target_t if _magnitude(magnitude) == "t" else self.target_m3


@dataclass(frozen=True, slots=True)
class Front:
    """Un frente (RF-022-10): su ``code`` inmutable, su ``name``, su ``domain`` (los **nombres** de sus fases en la partición; una o varias), su ``mode`` (``azimuth``: una
    línea de arranque y un azimut de avance; ``distance``: un punto o una línea de arranque y la distancia por el recinto), su ``azimuth_deg`` (hacia donde **avanza** la
    excavación, desde el norte, horario), su ``z_ref_m`` (la cota de referencia **fijada** por la persona; ``None``: se calcula, P-6), su ``profile`` (el nombre de su
    perfil de banco de la 013), su ``final`` (el nombre de su superficie final), su ``start`` (el de su capa de arranque) y su reparto: ``shares``, periodo (su código) → %
    del objetivo de ese periodo. Lo que falta es ``None`` y un periodo sin reparto, sin clave. Un modo desconocido es un error del programa. **Sus rampas por guía** (spec 032, T31;
    RF-032-22 con la DIFF-022j): ``ramps``, periodo (su código) → los códigos de sus definiciones de rampa (``des_pit_ramp``) en ese avance, en su orden; un periodo sin rampas, sin
    clave."""

    code: str
    name: str
    domain: tuple[str, ...] = ()
    mode: str | None = None
    azimuth_deg: float | None = None
    z_ref_m: float | None = None
    profile: str | None = None
    final: str | None = None
    start: str | None = None
    shares: Mapping[str, float] = field(default_factory=dict)
    ramps: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _text(self.code, "el código de un frente")
        _text(self.name, "el nombre de un frente")
        if self.mode is not None and self.mode not in FRONT_MODES:
            raise ValueError(f"el modo de un frente es uno de {', '.join(FRONT_MODES)}, no {self.mode!r}")
        if isinstance(self.domain, str):
            raise TypeError("el dominio de un frente es una lista de nombres de fase, no un texto")
        object.__setattr__(self, "domain", tuple(_text(item, "una fase del dominio") for item in self.domain))
        for attr in ("azimuth_deg", "z_ref_m"):
            object.__setattr__(self, attr, _optional_real(getattr(self, attr), f"«{attr}» del frente «{self.code}»"))
        for attr in ("profile", "final", "start"):
            object.__setattr__(self, attr, _optional_text(getattr(self, attr), f"«{attr}» del frente «{self.code}»"))
        shares = {_text(code, "el periodo de un reparto"): _real(value, f"el reparto del frente «{self.code}» en «{code}»")
                  for code, value in dict(self.shares).items()}
        object.__setattr__(self, "shares", MappingProxyType(shares))
        ramps: dict[str, tuple[str, ...]] = {}
        for code, codes in dict(self.ramps).items():
            if isinstance(codes, str):
                raise TypeError(f"las rampas del frente «{self.code}» en «{code}» son una lista de códigos, no un texto")
            found = tuple(dict.fromkeys(_text(item, "el código de una rampa por guía") for item in codes))
            if found:
                ramps[_text(code, "el periodo de unas rampas")] = found
        object.__setattr__(self, "ramps", MappingProxyType(ramps))

    def renamed(self, name: str) -> Front:
        """El mismo frente con otro nombre: el código (y con él sus parámetros) no cambia."""
        return replace(self, name=name)

    @property
    def shown(self) -> str:
        """El nombre para una persona: el nombre o, si está vacío, el código."""
        return self.name.strip() or self.code

    def share(self, period: str) -> float | None:
        """El reparto (%) del frente en el periodo ``period`` (su código); ``None`` si no lo tiene."""
        return self.shares.get(period)

    def ramps_in(self, period: str) -> tuple[str, ...]:
        """Los códigos de las rampas por guía del frente en el periodo ``period`` (spec 032, T31); ninguno si no tiene."""
        return self.ramps.get(period, ())


@dataclass(frozen=True, slots=True)
class Fill:
    """El relleno del hueco o la escombrera que se declara para un periodo (RF-022-15, D-3): su ``code`` inmutable, su ``name``, su ``kind`` (``fill`` o ``dump``), el
    ``period`` (su código) y la ``surface`` (su nombre: **la forma completa al final de ese periodo**, de la versión o del proyecto; no un espesor). Una clase
    desconocida es un error del programa."""

    code: str
    name: str
    kind: str
    period: str
    surface: str = ""

    def __post_init__(self) -> None:
        _text(self.code, "el código de un relleno")
        _text(self.name, "el nombre de un relleno")
        if self.kind not in FILL_KINDS:
            raise ValueError(f"la clase de un relleno es una de {', '.join(FILL_KINDS)}, no {self.kind!r}")
        _text(self.period, "el periodo de un relleno")
        _text(self.surface, "la superficie de un relleno")

    def renamed(self, name: str) -> Fill:
        """El mismo relleno con otro nombre: el código no cambia."""
        return replace(self, name=name)

    @property
    def shown(self) -> str:
        """El nombre para una persona: el nombre o, si está vacío, el código."""
        return self.name.strip() or self.code


def _magnitude(value: object) -> str:
    if value not in MAGNITUDES:
        raise ValueError(f"la magnitud de un plan es una de {', '.join(MAGNITUDES)}, no {value!r}")
    return str(value)


def _default_of(param: PlanParam) -> Any:
    """El valor por defecto declarado de un valor del plan (``None`` si no tiene)."""
    pattern = f"res.plan.{{p}}.{param.value}"
    for family in PLAN_FAMILIES:
        if family.pattern == pattern:
            return family.template.default
    raise KeyError(pattern)  # inalcanzable: todo PlanParam tiene su familia


@dataclass(frozen=True, slots=True)
class Plan:
    """Un plan de avances (RF-022-08, 09; plan 022 §5.2.2): su ``code`` inmutable (``[a-z][a-z0-9_]*``), su ``name``, los valores del plan (``None``: sin declarar; sin
    valor por defecto salvo lo de :mod:`reserves.params`) y sus ``periods``, ``fronts`` y ``fills`` en su orden. Un código mal escrito no se rechaza al construir (lo
    dice :meth:`problems`); un tipo que no es el suyo, sí (:class:`TypeError`)."""

    code: str
    name: str
    start_date: str | None = None
    production_t: float | None = None
    production_m3: float | None = None
    magnitude: str | None = None
    days_per_year: float | None = None
    tolerance_pct: float | None = None
    restore_lag_m: float | None = None
    restore_angle_deg: float | None = None
    turn_radius_m: float | None = None
    periods: tuple[Period, ...] = ()
    fronts: tuple[Front, ...] = ()
    fills: tuple[Fill, ...] = ()

    def __post_init__(self) -> None:
        _text(self.code, "el código de un plan")
        _text(self.name, "el nombre de un plan")
        object.__setattr__(self, "start_date", _optional_text(self.start_date, "la fecha de inicio"))
        if self.magnitude is not None and self.magnitude not in MAGNITUDES:
            raise ValueError(f"la magnitud de un plan es una de {', '.join(MAGNITUDES)}, no {self.magnitude!r}")
        for attr in ("production_t", "production_m3", "days_per_year", "tolerance_pct", "restore_lag_m", "restore_angle_deg", "turn_radius_m"):
            object.__setattr__(self, attr, _optional_real(getattr(self, attr), f"«{attr}» del plan «{self.code}»"))
        object.__setattr__(self, "periods", _tuple_of(self.periods, Period, "los periodos de un plan"))
        object.__setattr__(self, "fronts", _tuple_of(self.fronts, Front, "los frentes de un plan"))
        object.__setattr__(self, "fills", _tuple_of(self.fills, Fill, "los rellenos de un plan"))

    # --- Lo derivado y lo efectivo -------------------------------------------------------------------------------------------

    @property
    def shown(self) -> str:
        """El nombre para una persona: el nombre o, si está vacío, el código."""
        return self.name.strip() or self.code

    @property
    def effective_magnitude(self) -> str:
        """La magnitud con que trabaja el plan (D-4): la declarada o, sin ella, la ``t`` por defecto (ADOPTADO, :mod:`reserves.params`)."""
        return self.magnitude if self.magnitude is not None else str(_default_of(PlanParam.MAGNITUDE))

    @property
    def effective_days_per_year(self) -> float:
        """Los días del año de cálculo (D-19): los declarados o los 365,25 por defecto (ADOPTADO, :mod:`reserves.params`)."""
        return self.days_per_year if self.days_per_year is not None else float(_default_of(PlanParam.DAYS_PER_YEAR))

    @property
    def effective_tolerance_pct(self) -> float:
        """La tolerancia de calibración (%, D-5): la declarada o el 0,5 % por defecto (ADOPTADO, :mod:`reserves.params`), referida al objetivo del periodo (H-5)."""
        return self.tolerance_pct if self.tolerance_pct is not None else float(_default_of(PlanParam.TOLERANCE))

    def production(self, magnitude: str | None = None) -> float | None:
        """La producción anual en la magnitud ``magnitude`` (t/año o m³/año; sin ella, la del plan); ``None`` si no se declaró."""
        chosen = self.effective_magnitude if magnitude is None else _magnitude(magnitude)
        return self.production_t if chosen == "t" else self.production_m3

    def period(self, code: str) -> Period:
        """El periodo de código ``code``; :class:`KeyError` si no está."""
        return _find(self.periods, code, "periodo")

    def front(self, code: str) -> Front:
        """El frente de código ``code``; :class:`KeyError` si no está."""
        return _find(self.fronts, code, "frente")

    def fill(self, code: str) -> Fill:
        """El relleno de código ``code``; :class:`KeyError` si no está."""
        return _find(self.fills, code, "relleno")

    def new_code(self, kind: str, name: str) -> str:
        """El código de un periodo, un frente o un relleno **nuevo** de nombre ``name`` (:func:`element_code`), distinto de los de su clase en el plan."""
        taken = {"period": self.periods, "front": self.fronts, "fill": self.fills}.get(kind)
        if taken is None:
            raise ValueError(f"«{kind}» no es un elemento del plan: es uno de {', '.join(_KIND_PREFIX)}")
        return element_code(kind, name, (item.code for item in taken))

    def share_sum(self, period: str) -> float:
        """La suma de los repartos (%) de los frentes en el periodo ``period`` (su código); lo que no se declaró cuenta cero."""
        return math.fsum(front.shares.get(period, 0.0) for front in self.fronts)

    # --- Cambiar un elemento: por código (el código no cambia) ---------------------------------------------------------------

    def renamed(self, name: str) -> Plan:
        """El mismo plan con otro nombre: el código (y con él sus parámetros) no cambia."""
        return replace(self, name=name)

    def with_period(self, period: Period) -> Plan:
        """El plan con ``period``: sustituye al de su código o, si no hay, se añade al final."""
        return replace(self, periods=_put(self.periods, period))

    def with_front(self, front: Front) -> Plan:
        """El plan con ``front``: sustituye al de su código o, si no hay, se añade al final."""
        return replace(self, fronts=_put(self.fronts, front))

    def with_fill(self, fill: Fill) -> Plan:
        """El plan con ``fill``: sustituye al de su código o, si no hay, se añade al final."""
        return replace(self, fills=_put(self.fills, fill))

    def without_period(self, code: str) -> Plan:
        """El plan sin el periodo ``code``, **con** lo que dependía de él: el reparto de cada frente en ese periodo, sus rampas por guía en él y los rellenos declarados para él.
        :class:`KeyError` si no está."""
        self.period(code)
        fronts = tuple(replace(front, shares={key: value for key, value in front.shares.items() if key != code},
                               ramps={key: value for key, value in front.ramps.items() if key != code}) for front in self.fronts)
        return replace(self, periods=tuple(item for item in self.periods if item.code != code), fronts=fronts,
                       fills=tuple(item for item in self.fills if item.period != code))

    def without_front(self, code: str) -> Plan:
        """El plan sin el frente ``code`` (con su reparto, que es suyo). :class:`KeyError` si no está."""
        self.front(code)
        return replace(self, fronts=tuple(item for item in self.fronts if item.code != code))

    def without_fill(self, code: str) -> Plan:
        """El plan sin el relleno ``code``. :class:`KeyError` si no está."""
        self.fill(code)
        return replace(self, fills=tuple(item for item in self.fills if item.code != code))

    # --- Los valores como parámetros -----------------------------------------------------------------------------------------

    def values(self) -> dict[str, float | str | None]:
        """Cada parámetro del plan por clave (``reserves.params``) con su valor o ``None`` (sin declarar): los del plan, los de cada periodo, los de cada frente y el reparto
        de cada frente en cada periodo y (spec 032, T31) sus rampas por guía en cada periodo (los códigos separados por comas; ``None``, ninguna). Es lo que guarda ``reserves.plan_store.edit_plan`` y lo que :meth:`from_values` vuelve a leer."""
        found: dict[str, float | str | None] = {}
        for param in PlanParam:
            found[plan_key(self.code, param)] = getattr(self, param.value)
        for period in self.periods:
            for pparam in PeriodParam:
                found[period_key(self.code, period.code, pparam)] = getattr(period, pparam.value)
        for front in self.fronts:
            for fparam in FrontParam:
                found[front_key(self.code, front.code, fparam)] = getattr(front, fparam.value)
            for period in self.periods:
                found[share_key(self.code, front.code, period.code)] = front.shares.get(period.code)
            for period in self.periods:
                codes = front.ramps_in(period.code)
                found[ramps_key(self.code, front.code, period.code)] = ", ".join(codes) if codes else None
        return found

    @classmethod
    def from_values(cls, code: str, name: str, periods: Sequence[tuple[str, str]], fronts: Sequence[tuple[str, str, Sequence[str]]],
                    fills: Sequence[tuple[str, str, str, str, str]], values: Mapping[str, Any]) -> Plan:
        """El plan que dicen la estructura guardada —``periods`` ``(código, nombre)``, ``fronts`` ``(código, nombre, dominio)`` y ``fills`` ``(código, nombre, clase,
        periodo, superficie)``, en su orden— y los valores ``values`` por clave (lo que no está, o es ``None``, queda sin declarar)."""
        built_periods = tuple(Period(item_code, item_name, **{pparam.value: values.get(period_key(code, item_code, pparam)) for pparam in PeriodParam})
                              for item_code, item_name in periods)
        built_fronts = []
        for item_code, item_name, domain in fronts:
            shares = {period.code: values[share_key(code, item_code, period.code)] for period in built_periods
                      if values.get(share_key(code, item_code, period.code)) is not None}
            ramps = {period.code: ramp_codes(values.get(ramps_key(code, item_code, period.code))) for period in built_periods}
            built_fronts.append(Front(item_code, item_name, tuple(domain), shares=shares, ramps=ramps,
                                      **{fparam.value: values.get(front_key(code, item_code, fparam)) for fparam in FrontParam}))
        built_fills = tuple(Fill(*item) for item in fills)
        return cls(code, name, periods=built_periods, fronts=tuple(built_fronts), fills=built_fills,
                   **{param.value: values.get(plan_key(code, param)) for param in PlanParam})

    # --- Comprobar ---------------------------------------------------------------------------------------------------------

    def problems(self) -> tuple[Problem, ...]:
        """Lo que hace inválida la **estructura** del plan, como lista: nombres vacíos o repetidos, códigos que no valen o se repiten, un periodo con un valor que no le toca
        por su modo o con el objetivo de la otra magnitud, un «resto» que no es el último (o que hay más de uno), un frente sin fases o con una fase repetida, un reparto o un
        relleno de un periodo que no existe, un relleno sin superficie y una fecha que no es ``AAAA-MM-DD``. No mira los rangos de los valores ni los repartos ni los
        dominios: son de :meth:`validate`."""
        found: list[Problem] = []
        if not self.name.strip():
            found.append(Problem("res.plan_name_empty", self.code))
        if _CODE.fullmatch(self.code) is None:
            found.append(Problem("res.plan_code_invalid", self.shown, {"code": self.code}))
        if self.start_date is not None and not _is_date(self.start_date):
            found.append(Problem("res.plan_start_date", self.shown, {"value": self.start_date}))
        for kind_items in (self.periods, self.fronts, self.fills):
            found.extend(_identities(kind_items))
        magnitude = self.effective_magnitude
        other = "m3" if magnitude == "t" else "t"
        if (self.production_m3 if magnitude == "t" else self.production_t) is not None:
            found.append(Problem("res.plan_magnitude_mismatch", self.shown, {"field": f"production_{other}", "magnitude": magnitude,
                                                                             "value": self.production(other)}))
        last = len(self.periods) - 1
        for position, period in enumerate(self.periods):
            if period.is_rest and position != last:
                found.append(Problem("res.plan_rest_position", period.shown))
            if period.mode in ("target", None) and period.target(other) is not None:  # con «years» o «rest» lo dice res.plan_period_extra
                found.append(Problem("res.plan_magnitude_mismatch", period.shown, {"field": f"target_{other}", "magnitude": magnitude,
                                                                                  "value": period.target(other)}))
            mine, theirs = f"target_{magnitude}", f"target_{other}"
            extra = ((mine, theirs) if period.mode in ("years", REST) else ()) + (("years",) if period.mode in ("target", REST) else ())
            for attr in extra:
                if getattr(period, attr) is not None:
                    found.append(Problem("res.plan_period_extra", period.shown, {"mode": period.mode, "field": attr, "value": getattr(period, attr)}))
        known = {period.code for period in self.periods}
        for front in self.fronts:
            if not front.domain:
                found.append(Problem("res.plan_front_no_domain", front.shown))
            for phase in dict.fromkeys(item for item in front.domain if front.domain.count(item) > 1):
                found.append(Problem("res.plan_front_phase_repeated", front.shown, {"value": phase}))
            for period_code in front.shares:
                if period_code not in known:
                    found.append(Problem("res.plan_share_period_unknown", front.shown, {"code": period_code}))
            for period_code in front.ramps:
                if period_code not in known:
                    found.append(Problem("res.plan_ramp_period_unknown", front.shown, {"code": period_code}))
        owners: dict[str, tuple[str, str]] = {}
        for front in self.fronts:  # una rampa por guía es de un solo avance (spec 032, T31): «Traer las pistas…» la copia con otro código
            for period_code, codes in front.ramps.items():
                for ramp in codes:
                    if ramp in owners and owners[ramp] != (front.code, period_code):
                        found.append(Problem("res.plan_ramp_repeated", front.shown, {"code": ramp}))
                    owners.setdefault(ramp, (front.code, period_code))
        for fill in self.fills:
            if fill.period not in known:
                found.append(Problem("res.plan_fill_period_unknown", fill.shown, {"code": fill.period}))
            if not fill.surface.strip():
                found.append(Problem("res.plan_fill_surface_missing", fill.shown))
        return tuple(found)

    def validate(self) -> None:
        """Comprueba el plan **antes de guardarlo o calcularlo** (RF-022-10; §8 de la spec), en este orden, y se detiene en el primer rechazo, sin guardar nada: la estructura
        (:class:`PlanError`, ``res.plan_invalid`` con toda la lista); cada valor con su rango (:class:`~core.params.ParamError`, con la clave y el rango: una producción
        cero o negativa, un periodo sin duración, un azimut de 360°…); los dominios (``res.advance_domains_overlap``: dos frentes no comparten ninguna fase, H-8) y, si el
        plan tiene frentes, los repartos de cada periodo (``res.advance_share_sum``: suman 100 % con dos decimales, y dice el periodo y la suma)."""
        found = self.problems()
        if found:
            raise PlanError(self.shown, found)
        for key, value in self.values().items():
            if value is not None:
                check_value(key, value)
        for position, front in enumerate(self.fronts):
            for other in self.fronts[position + 1:]:
                common = next((phase for phase in front.domain if phase in other.domain), None)
                if common is not None:
                    raise ResError("res.advance_domains_overlap", obj=f"Plan «{self.shown}»", field=f"res.plan.{self.code}.front.{front.code}",
                                   value=common, front=front.shown, other=other.shown)
        if self.fronts:
            for period in self.periods:
                total = round(self.share_sum(period.code), SHARE_DECIMALS)
                if total != SHARE_TOTAL:
                    raise ResError("res.advance_share_sum", obj=f"Plan «{self.shown}»", field=f"res.plan.{self.code}.share.*.{period.code}", value=total,
                                   period=period.shown)

    def missing(self) -> tuple[str, ...]:
        """Las claves de los valores que **faltan para calcular** (``res.advance_param_missing``, que dice el plan y el campo; la prepara T29): la fecha de inicio, la
        producción de la magnitud, de cada periodo su modo y lo que pide (la duración o el objetivo; «el resto» nada), de cada frente su modo, su perfil, su superficie final,
        su capa de arranque y, por azimut, su azimut, y el reparto de cada frente en cada periodo. El retraso, el ángulo y el radio de revuelta solo hacen falta con
        restauración y con pistas: los pide quien las usa."""
        need: list[str] = []
        if self.start_date is None:
            need.append(plan_key(self.code, PlanParam.START_DATE))
        magnitude = self.effective_magnitude
        if self.production(magnitude) is None:
            need.append(plan_key(self.code, f"production_{magnitude}"))
        for period in self.periods:
            if period.mode is None:
                need.append(period_key(self.code, period.code, PeriodParam.MODE))
            elif period.mode == "years" and period.years is None:
                need.append(period_key(self.code, period.code, PeriodParam.YEARS))
            elif period.mode == "target" and period.target(magnitude) is None:
                need.append(period_key(self.code, period.code, f"target_{magnitude}"))
        for front in self.fronts:
            for fparam in (FrontParam.MODE, FrontParam.PROFILE, FrontParam.FINAL, FrontParam.START):
                if getattr(front, fparam.value) is None:
                    need.append(front_key(self.code, front.code, fparam))
            if front.mode == "azimuth" and front.azimuth_deg is None:
                need.append(front_key(self.code, front.code, FrontParam.AZIMUTH))
            for period in self.periods:
                if front.share(period.code) is None:
                    need.append(share_key(self.code, front.code, period.code))
        return tuple(need)


def _find(items: Sequence[Any], code: str, what: str) -> Any:
    for item in items:
        if item.code == code:
            return item
    raise KeyError(f"el plan no tiene el {what} «{code}»")


def _put(items: Sequence[Any], item: Any) -> tuple[Any, ...]:
    """``items`` con ``item`` en lugar del de su código o, si no hay, al final."""
    found = [item if other.code == item.code else other for other in items]
    if all(other.code != item.code for other in items):
        found.append(item)
    return tuple(found)


def _is_date(text: str) -> bool:
    """Si ``text`` es una fecha que existe escrita ``AAAA-MM-DD`` (nada de las otras formas ISO que admite ``fromisoformat``)."""
    if _DATE.fullmatch(text) is None:
        return False
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _identities(items: Sequence[Any]) -> list[Problem]:
    """El nombre vacío o repetido y el código que no vale o se repite entre los ``items`` de una misma clase."""
    found: list[Problem] = []
    codes: set[str] = set()
    names: set[str] = set()
    for item in items:
        shown = item.shown
        if not item.name.strip():
            found.append(Problem("res.plan_name_empty", item.code))
        elif item.name.strip().casefold() in names:
            found.append(Problem("res.plan_name_repeated", item.code, {"value": item.name.strip()}))
        names.add(item.name.strip().casefold())
        if _CODE.fullmatch(item.code) is None:
            found.append(Problem("res.plan_code_invalid", shown, {"code": item.code}))
        elif item.code in codes:
            found.append(Problem("res.plan_code_repeated", shown, {"code": item.code}))
        codes.add(item.code)
    return found


# --- Lo que lee el cálculo (§5.3.1) --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BenchSpec:
    """El perfil de banco de un frente, ya leído (la 013): su ``code``, la altura ``height_m`` ``h`` (> 0), el ángulo de cara ``face_deg`` ``α`` (en (0; 90)), la berma
    ``berm_m`` ``B`` (≥ 0) y la cota de ancla ``anchor_m`` ``z₀``. El avance de un banco es :attr:`run_m`. Un valor fuera de rango es un error del programa (la preparación
    ya lo rechazó con el perfil y su campo)."""

    code: str
    height_m: float
    face_deg: float
    berm_m: float
    anchor_m: float

    def __post_init__(self) -> None:
        _text(self.code, "el código de un perfil")
        object.__setattr__(self, "height_m", _real(self.height_m, "la altura de banco"))
        object.__setattr__(self, "face_deg", _real(self.face_deg, "el ángulo de cara"))
        object.__setattr__(self, "berm_m", _real(self.berm_m, "la berma"))
        object.__setattr__(self, "anchor_m", _real(self.anchor_m, "la cota de ancla"))
        if self.height_m <= 0.0:
            raise ValueError(f"la altura de banco {self.height_m!r} no es > 0")
        if not 0.0 < self.face_deg < 90.0:
            raise ValueError(f"el ángulo de cara {self.face_deg!r} no está en (0; 90)°")
        if self.berm_m < 0.0:
            raise ValueError(f"la berma {self.berm_m!r} es < 0")

    @property
    def foot_m(self) -> float:
        """La huella horizontal de una cara, ``h / tan α`` (m)."""
        return self.height_m / math.tan(math.radians(self.face_deg))

    @property
    def run_m(self) -> float:
        """El avance de un banco, ``a = h / tan α + B`` (m)."""
        return self.foot_m + self.berm_m


@dataclass(frozen=True, slots=True, eq=False)
class PhaseDomain:
    """Una fase de la partición tal como la lee el avance: su ``name`` (el que nombran los dominios de los frentes), sus ``polygons`` (:class:`~reserves.polygons.Polygon`,
    absolutos, float64; al menos uno) y si ``counts`` para la producción (D-15: ``True`` por defecto; lo que no cuenta no entra en la calibración y sus cifras salen
    aparte)."""

    name: str
    polygons: tuple[Polygon, ...]
    counts: bool = True

    def __post_init__(self) -> None:
        _text(self.name, "el nombre de una fase")
        object.__setattr__(self, "polygons", _tuple_of(self.polygons, Polygon, f"los polígonos de la fase «{self.name}»"))
        if not self.polygons:
            raise ValueError(f"la fase «{self.name}» tiene al menos un polígono")
        if not isinstance(self.counts, bool):
            raise TypeError("«counts» de una fase es verdadero o falso")


@dataclass(frozen=True, slots=True, eq=False)
class FrontInput:
    """Lo que lee el cálculo de un frente del plan (``front``: su código): su perfil de banco (``profile``), su superficie final (``final``: float64 de la rejilla entera,
    ``NaN`` sin dato) y su geometría de arranque (``start_xy``: ``(k, 2)`` absolutas, float64; un punto o una línea). Todo de solo lectura."""

    front: str
    profile: BenchSpec
    final: np.ndarray
    start_xy: np.ndarray

    def __post_init__(self) -> None:
        _text(self.front, "el código de un frente")
        if not isinstance(self.profile, BenchSpec):
            raise TypeError(f"el perfil de un frente es un BenchSpec, no {self.profile!r}")
        start = np.asarray(self.start_xy, dtype=np.float64)
        if start.ndim != 2 or start.shape[1] != 2 or start.shape[0] < 1 or not np.isfinite(start).all():
            raise ValueError(f"el arranque del frente «{self.front}» es un array (k, 2) finito de coordenadas absolutas, con al menos un punto")
        if start.flags.writeable:
            start = start.copy()
            start.flags.writeable = False
        object.__setattr__(self, "start_xy", start)
        object.__setattr__(self, "final", np.asarray(self.final, dtype=np.float64))  # la forma la comprueba el AdvanceJob (conoce la rejilla)


@dataclass(frozen=True, slots=True, eq=False)
class FillInput:
    """La superficie de un relleno o una escombrera del plan (``fill``: su código), ya leída: float64 de la rejilla entera, ``NaN`` fuera de su huella (RF-022-15)."""

    fill: str
    surface: np.ndarray

    def __post_init__(self) -> None:
        _text(self.fill, "el código de un relleno")
        object.__setattr__(self, "surface", np.asarray(self.surface, dtype=np.float64))


@dataclass(frozen=True, slots=True, eq=False)
class FixedAdvance:
    """Un avance **fijado** a mano (RF-022-14, H-10): el ``front`` (su código), el ``period`` (su código) y el polígono del **área avanzada** que edita la persona
    (``polygons``: :class:`~reserves.polygons.Polygon`, absolutos, float64; la capa ``res_apx_``). El contorno **no se mueve**: la escalera se mide desde su borde y los
    avances posteriores se calibran contra el acumulado real (D-9)."""

    front: str
    period: str
    polygons: tuple[Polygon, ...]

    def __post_init__(self) -> None:
        _text(self.front, "el frente de un avance fijado")
        _text(self.period, "el periodo de un avance fijado")
        object.__setattr__(self, "polygons", _tuple_of(self.polygons, Polygon, "los polígonos de un avance fijado"))
        if not self.polygons:
            raise ValueError("un avance fijado tiene al menos un polígono")


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceGuide:
    """Una **rampa por guía** en el frente de un avance (spec 032, T20; RF-032-22 con la DIFF-022j de la spec 022): el ``front`` y el ``period`` (sus
    códigos) y la rampa ya leída (``ramp``: :class:`~design.pit_guide_front.FrontRamp`, su definición, la capa de su guía y su perfil de pista). Se inserta
    en los bancos de ese frente al final de ese periodo con las reglas de la 032 y entra en su excavación y en su MDT."""

    front: str
    period: str
    ramp: FrontRamp

    def __post_init__(self) -> None:
        _text(self.front, "el frente de una rampa por guía")
        _text(self.period, "el periodo de una rampa por guía")
        from ..design.pit_guide_front import FrontRamp  # al crearla: el plan sin rampas por guía no carga la cadena de la 032

        if not isinstance(self.ramp, FrontRamp):
            raise TypeError(f"la rampa por guía de un avance es una FrontRamp, no {self.ramp!r}")


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceJob:
    """Lo que necesita calcular un plan de avances, ya leído y **sin nada del proyecto** (plan 022 §5.3.1; lo que ``PitJob`` a la 018): el ``plan`` (:class:`Plan`), la
    rejilla (``grid``), la superficie de partida (``start``, m, float64, ``NaN`` sin dato), las ``phases`` (:class:`PhaseDomain`), lo leído de cada frente (``fronts``) y de cada
    relleno (``fills``), la superficie ``restored`` (``None``: sin restauración progresiva, RF-022-16), los avances ``fixed`` (RF-022-14), la columna de materiales
    (``column``; ``None``: solo se puede calibrar en m³, §8 de la spec) con sus bases (``bases``) y espesores (``thicknesses``) por unidad y los ``params`` de la 011 por clave
    (``reserves.params``: densidades, K y porcentajes: la calibración usa las densidades y no los K, P-8), el espesor mínimo (``min_thickness_m``) y el umbral de presencia
    (``presence_m``) de la 011, la tolerancia de cara de la 013 (``face_tolerance_deg``) y el factor de escala de la proyección (``point_scale``; ``None``: no disponible).

    **No lleva** ruta de fichero, conexión, proyecto ni versión: se calcula sin proyecto y se reproduce con el mismo resultado bit a bit. Los arrays son de la **rejilla
    entera** y de solo lectura. :class:`TypeError` o :class:`ValueError` (errores del programa: la preparación rechazó antes, con su plan, su campo y su valor) si un tipo
    no es el suyo, un array no es de la forma de la rejilla, un frente, un relleno, un avance fijado o una fase del dominio no está donde debe o un código se repite."""

    plan: Plan
    grid: Grid
    start: np.ndarray
    phases: tuple[PhaseDomain, ...]
    fronts: tuple[FrontInput, ...]
    fills: tuple[FillInput, ...] = ()
    restored: np.ndarray | None = None
    fixed: tuple[FixedAdvance, ...] = ()
    column: MaterialColumn | None = None
    bases: Mapping[str, np.ndarray] = field(default_factory=dict)
    thicknesses: Mapping[str, np.ndarray] = field(default_factory=dict)
    params: Mapping[str, Any] = field(default_factory=dict)
    min_thickness_m: float = 0.0
    presence_m: float = 0.0
    face_tolerance_deg: float = 0.0
    point_scale: float | None = None
    ramps: tuple[AdvanceGuide, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.plan, Plan):
            raise TypeError(f"el plan de un cálculo es un Plan, no {self.plan!r}")
        if not isinstance(self.grid, Grid):
            raise TypeError(f"la rejilla de un cálculo es un Grid, no {self.grid!r}")
        shape = self.grid.shape
        object.__setattr__(self, "start", _readonly(self.start, shape, np.float64, "la superficie de partida"))
        if self.restored is not None:
            object.__setattr__(self, "restored", _readonly(self.restored, shape, np.float64, "la superficie restaurada"))
        object.__setattr__(self, "phases", _tuple_of(self.phases, PhaseDomain, "las fases de un cálculo"))
        _unique((item.name for item in self.phases), "el nombre de una fase")
        known_phases = {item.name for item in self.phases}
        object.__setattr__(self, "fronts", _tuple_of(self.fronts, FrontInput, "los frentes de un cálculo"))
        _unique((item.front for item in self.fronts), "el frente de un cálculo")
        if {item.front for item in self.fronts} != {item.code for item in self.plan.fronts}:
            raise ValueError("los frentes leídos no son los del plan: cada frente del plan lleva su perfil, su final y su arranque")
        fronts = []
        for item in self.fronts:
            fronts.append(replace(item, final=_readonly(item.final, shape, np.float64, f"la superficie final del frente «{item.front}»")))
        object.__setattr__(self, "fronts", tuple(fronts))
        for front in self.plan.fronts:
            missing = [phase for phase in front.domain if phase not in known_phases]
            if missing:
                raise ValueError(f"el dominio del frente «{front.code}» nombra fases que la partición no tiene: {', '.join(missing)}")
        object.__setattr__(self, "fills", _tuple_of(self.fills, FillInput, "los rellenos de un cálculo"))
        _unique((item.fill for item in self.fills), "el relleno de un cálculo")
        if {item.fill for item in self.fills} != {item.code for item in self.plan.fills}:
            raise ValueError("las superficies leídas no son las de los rellenos del plan")
        object.__setattr__(self, "fills", tuple(replace(item, surface=_readonly(item.surface, shape, np.float64, f"la superficie del relleno «{item.fill}»"))
                                                for item in self.fills))
        object.__setattr__(self, "fixed", _tuple_of(self.fixed, FixedAdvance, "los avances fijados de un cálculo"))
        _unique((f"{item.front}/{item.period}" for item in self.fixed), "el avance fijado")
        for item in self.fixed:
            if item.front not in {front.code for front in self.plan.fronts} or item.period not in {period.code for period in self.plan.periods}:
                raise ValueError(f"el avance fijado «{item.front}/{item.period}» no es de un frente y un periodo del plan")
        if self.column is not None and not isinstance(self.column, MaterialColumn):
            raise TypeError(f"la columna de un cálculo es una MaterialColumn, no {self.column!r}")
        for name in ("bases", "thicknesses"):
            object.__setattr__(self, name, MappingProxyType({key: _readonly(value, shape, np.float64, f"«{name}» de «{key}»")
                                                              for key, value in dict(getattr(self, name)).items()}))
        object.__setattr__(self, "params", MappingProxyType(dict(self.params)))
        for name in ("min_thickness_m", "presence_m", "face_tolerance_deg"):
            object.__setattr__(self, name, _non_negative(getattr(self, name), f"«{name}»"))
        if self.point_scale is not None:
            object.__setattr__(self, "point_scale", _real(self.point_scale, "el factor de escala"))
        object.__setattr__(self, "ramps", _tuple_of(self.ramps, AdvanceGuide, "las rampas por guía de un cálculo"))
        _unique((item.ramp.ramp.code for item in self.ramps), "la rampa por guía de un cálculo")
        for item in self.ramps:
            if item.front not in {front.code for front in self.plan.fronts} or item.period not in {period.code for period in self.plan.periods}:
                raise ValueError(f"la rampa por guía «{item.ramp.ramp.code}» es del avance «{item.front}/{item.period}», que no es de un frente y un periodo del plan")

    def front_input(self, code: str) -> FrontInput:
        """Lo leído del frente de código ``code``; :class:`KeyError` si no está."""
        for item in self.fronts:
            if item.front == code:
                return item
        raise KeyError(f"el cálculo no tiene el frente «{code}»")

    def fill_input(self, code: str) -> FillInput:
        """La superficie del relleno de código ``code``; :class:`KeyError` si no está."""
        for item in self.fills:
            if item.fill == code:
                return item
        raise KeyError(f"el cálculo no tiene el relleno «{code}»")

    def phase(self, name: str) -> PhaseDomain:
        """La fase de nombre ``name``; :class:`KeyError` si no está."""
        for item in self.phases:
            if item.name == name:
                return item
        raise KeyError(f"la partición no tiene la fase «{name}»")


# --- Lo que da el cálculo ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PeriodDates:
    """Las fechas y los objetivos de un periodo (A7; RF-022-09; ``reserves.advance_calendar.schedule``): su ``period`` (código), su inicio y su fin (``start`` y ``end``:
    fechas; el fin es ``inicio + round(Σ años × días por año)`` días), su duración en años (``years``), su objetivo (``target``) y el objetivo acumulado
    (``cumulative``) en la magnitud del plan (t o m³) y si es «el resto» (``rest``). **CALCULADO**: nunca se guarda como valor del plan."""

    period: str
    start: datetime.date
    end: datetime.date
    years: float
    target: float
    cumulative: float
    rest: bool = False

    def __post_init__(self) -> None:
        _text(self.period, "el periodo de unas fechas")
        for attr in ("years", "target", "cumulative"):
            object.__setattr__(self, attr, _real(getattr(self, attr), f"«{attr}» de las fechas de «{self.period}»"))
        if self.end < self.start:
            raise ValueError(f"el periodo «{self.period}» termina ({self.end}) antes de empezar ({self.start})")

    @property
    def days(self) -> int:
        """Los días del periodo."""
        return (self.end - self.start).days


@dataclass(frozen=True, slots=True)
class AdvanceResult:
    """El avance de un frente (``front``) en un periodo (``period``), RF-022-12: la posición ``position_m`` (m, a lo largo de su azimut o por el recinto), lo alcanzado
    (``reached``) y el objetivo acumulado (``target``) del frente en la magnitud del plan (t o m³), el objetivo **del periodo** del frente (``period_target``, la base de la
    tolerancia, H-5; **0 si el reparto del frente en ese periodo es del 0 %**: el frente no avanza en él, T15), si está ``fixed`` (RF-022-14) y las ``evaluations`` que costó
    calibrarlo. Valores finitos. La diferencia y su % son derivados."""

    front: str
    period: str
    position_m: float
    reached: float
    target: float
    period_target: float
    fixed: bool = False
    evaluations: int = 0

    def __post_init__(self) -> None:
        _text(self.front, "el frente de un avance")
        _text(self.period, "el periodo de un avance")
        for attr in ("position_m", "reached", "target", "period_target"):
            object.__setattr__(self, attr, _real(getattr(self, attr), f"«{attr}» del avance «{self.front}/{self.period}»"))
        if self.period_target < 0.0:
            raise ValueError(f"el objetivo del periodo del avance «{self.front}/{self.period}» es ≥ 0, no {self.period_target!r}")
        if isinstance(self.evaluations, bool) or not isinstance(self.evaluations, int) or self.evaluations < 0:
            raise ValueError(f"las evaluaciones son un entero ≥ 0, no {self.evaluations!r}")

    @property
    def diff(self) -> float:
        """La diferencia ``alcanzado − objetivo`` (t o m³)."""
        return self.reached - self.target

    @property
    def diff_pct(self) -> float:
        """La diferencia en % **del objetivo del periodo** (D-5, H-5). En un periodo sin objetivo propio (reparto del 0 %) no hay a qué referirla: es la del objetivo
        acumulado (0 si tampoco lo hay)."""
        base = self.period_target if self.period_target > 0.0 else abs(self.target)
        return 100.0 * self.diff / base if base > 0.0 else 0.0


@dataclass(frozen=True, slots=True)
class MdtStep:
    """Un paso de la composición del MDT de un avance (A10; RF-022-15: «con cada paso anotado»): el ``period``, el ``step`` (de :data:`MDT_STEPS`), el ``area_m2`` que
    toca y el ``volume_m3`` que mueve (con signo: la excavación quita, el relleno y la restauración ponen; el paso ``start`` da el área con dato y volumen 0)."""

    period: str
    step: str
    area_m2: float
    volume_m3: float

    def __post_init__(self) -> None:
        _text(self.period, "el periodo de un paso")
        if self.step not in MDT_STEPS:
            raise ValueError(f"un paso del MDT es uno de {', '.join(MDT_STEPS)}, no {self.step!r}")
        object.__setattr__(self, "area_m2", _non_negative(self.area_m2, "el área de un paso"))
        object.__setattr__(self, "volume_m3", _real(self.volume_m3, "el volumen de un paso"))


@dataclass(frozen=True, slots=True)
class AdvanceGrid:
    """Una rejilla de un avance ya escrita **entera en su temporal** (``path``; la pone en su sitio quien confirma, como ``DifferenceGrid`` de la 011) con su hash de contenido
    (``digest``): la ``role`` (``excavation``: ``res_exc_``; ``surface``: ``res_mdt_``) del ``period``."""

    period: str
    role: str
    path: Path
    digest: ContentDigest

    def __post_init__(self) -> None:
        _text(self.period, "el periodo de una rejilla")
        if self.role not in GRID_ROLES:
            raise ValueError(f"el papel de una rejilla de avance es uno de {', '.join(GRID_ROLES)}, no {self.role!r}")
        object.__setattr__(self, "path", Path(self.path))


@dataclass(frozen=True, slots=True)
class AdvanceFinding:
    """Un hallazgo de un avance (RF-022-18 a 21, A13; también el aviso de capacidad de RF-022-20): su ``code`` de ``reserves.messages`` (``res.advance_*``, **un aviso**:
    un hallazgo nunca es un error ni corrige nada), el ``period`` (su código), el ``front`` (``""`` si no es de un frente), su ``place`` (``(x, y)`` absolutos, float64: el que
    encuadra «Ir a»), su ``area_m2``, su ``length_m``, su ``volume_m3`` y su ``max_diff_m`` (los que tenga) y los ``values`` de los marcadores de su texto."""

    code: str
    period: str
    front: str = ""
    place: tuple[float, float] | None = None
    area_m2: float | None = None
    length_m: float | None = None
    volume_m3: float | None = None
    max_diff_m: float | None = None
    values: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        message = MESSAGES.get(self.code)
        if message is None or not self.code.startswith("res.advance_") or message.severity != "warning":
            raise ValueError(f"«{self.code}» no es el aviso de un hallazgo de un avance (res.advance_*, aviso)")
        _text(self.period, "el periodo de un hallazgo")
        _text(self.front, "el frente de un hallazgo")
        if self.place is not None:
            x, y = self.place
            object.__setattr__(self, "place", (_real(x, "la x de un hallazgo"), _real(y, "la y de un hallazgo")))
        for attr in ("area_m2", "length_m", "volume_m3", "max_diff_m"):
            object.__setattr__(self, attr, _optional_real(getattr(self, attr), f"«{attr}» de un hallazgo"))
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))

    @property
    def severity(self) -> str:
        """Siempre ``warning``."""
        return MESSAGES[self.code].severity

    def text(self, language: str = "es") -> str:
        """El hallazgo en ``language``."""
        return render(self.code, language=language, **self.values)


@dataclass(frozen=True, slots=True, eq=False)
class RoadGroup:
    """Las pistas de un avance con la misma sección (RF-022-21, T51): el medio ancho de su calzada (``half_width_m``, m, ≥ 0) y sus ``axes`` por estaciones, cada uno ``(x, y, radio)`` en absolutas
    (float64; el radio, ``NaN`` en una recta: lo que lee ``design.advance_check.turn_curves_steps``) y los ``codes`` de las pistas (``RDW-001``)."""

    half_width_m: float
    axes: tuple[tuple[np.ndarray, np.ndarray, np.ndarray], ...]
    codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "half_width_m", _non_negative(self.half_width_m, "el medio ancho de una pista"))
        axes: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        for number, item in enumerate(self.axes, start=1):
            if not isinstance(item, (tuple, list)) or len(item) != 3:
                raise ValueError(f"la pista {number} es (x, y, radio) por estación, no {item!r}")
            east, north, radius = (np.asarray(part, dtype=np.float64) for part in item)
            if east.ndim != 1 or east.size == 0 or east.shape != north.shape or east.shape != radius.shape:
                raise ValueError(f"la pista {number} lleva x, y y radio en el mismo número de estaciones (una al menos), no {east.shape}, {north.shape} y {radius.shape}")
            axes.append((east, north, radius))
        object.__setattr__(self, "axes", tuple(axes))
        object.__setattr__(self, "codes", tuple(_text(code, "el código de una pista") for code in self.codes))


@dataclass(frozen=True, slots=True, eq=False)
class PeriodAccess:
    """Lo que el cálculo sabe de **la accesibilidad de las pistas de un avance** (RF-022-21, T51): el ``period`` (su código), la ``tail`` (el nombre de «el MDT del avance con pistas»,
    :func:`reserves.advance_recompute.advance_tail`), lo ``reachable`` (máscara booleana de la rejilla entera: las celdas alcanzables de las accesibilidades al día hechas sobre ``tail``; su unión
    si son varias), las pistas (``roads``: un :class:`RoadGroup` por medio ancho de calzada) y los códigos de las accesibilidades usadas (``accessibilities``). **Se lee del proyecto al preparar**
    (:mod:`reserves.advance_access`) y no es una entrada de ``res.advances`` (no se guarda ni se reproduce)."""

    period: str
    tail: str
    reachable: np.ndarray
    roads: tuple[RoadGroup, ...] = ()
    accessibilities: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _text(self.period, "el periodo de una accesibilidad")
        _text(self.tail, "el MDT con pistas de una accesibilidad")
        mask = np.asarray(self.reachable)
        if mask.dtype != np.bool_ or mask.ndim != 2 or 0 in mask.shape:
            raise ValueError(f"lo alcanzable de un avance es una máscara booleana de dos dimensiones, no de tipo {mask.dtype} y forma {mask.shape}")
        if mask.flags.writeable:
            mask = mask.view()
            mask.flags.writeable = False
        object.__setattr__(self, "reachable", mask)
        object.__setattr__(self, "roads", _tuple_of(self.roads, RoadGroup, "las pistas de un avance"))
        object.__setattr__(self, "accessibilities", tuple(_text(code, "el código de una accesibilidad") for code in self.accessibilities))


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceAccess:
    """La accesibilidad de las pistas de los avances de un plan (RF-022-21, T51): un :class:`PeriodAccess` por cada periodo cuyo MDT tiene pistas **y** una accesibilidad al día (los demás no
    tienen: sin pistas o sin accesibilidad no hay hallazgos de accesibilidad)."""

    periods: tuple[PeriodAccess, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "periods", _tuple_of(self.periods, PeriodAccess, "la accesibilidad de los avances"))
        _unique((item.period for item in self.periods), "el periodo de la accesibilidad")

    def of(self, period: str) -> PeriodAccess | None:
        """La accesibilidad del periodo ``period`` (su código), o ``None`` si no la tiene."""
        for item in self.periods:
            if item.period == period:
                return item
        return None


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceOutcome:
    """El resultado de calcular un plan (:func:`reserves.advance_compose.advance_steps`, T30; el último paso lo lleva): el ``plan`` (su código), la ``magnitude`` (``t`` o
    ``m3``) de lo alcanzado, las fechas de cada periodo (``dates``), el avance de cada frente en cada periodo (``results``), cada paso del MDT (``steps``), las rejillas
    escritas en sus temporales (``grids``) y los ``findings`` (con los avisos de capacidad, que **no impiden crear**). Un cálculo que no llega a su objetivo no tiene
    resultado: es un rechazo (``res.advance_domain_exhausted``, ``res.advance_jump``; RF-022-13)."""

    plan: str
    magnitude: str
    dates: tuple[PeriodDates, ...]
    results: tuple[AdvanceResult, ...]
    steps: tuple[MdtStep, ...] = ()
    grids: tuple[AdvanceGrid, ...] = ()
    findings: tuple[AdvanceFinding, ...] = ()

    def __post_init__(self) -> None:
        _text(self.plan, "el plan de un resultado")
        _magnitude(self.magnitude)
        object.__setattr__(self, "dates", _tuple_of(self.dates, PeriodDates, "las fechas de un resultado"))
        object.__setattr__(self, "results", _tuple_of(self.results, AdvanceResult, "los avances de un resultado"))
        object.__setattr__(self, "steps", _tuple_of(self.steps, MdtStep, "los pasos de un resultado"))
        object.__setattr__(self, "grids", _tuple_of(self.grids, AdvanceGrid, "las rejillas de un resultado"))
        object.__setattr__(self, "findings", _tuple_of(self.findings, AdvanceFinding, "los hallazgos de un resultado"))
        _unique((f"{item.front}/{item.period}" for item in self.results), "el avance")

    def result(self, front: str, period: str) -> AdvanceResult:
        """El avance del frente ``front`` en el periodo ``period`` (sus códigos); :class:`KeyError` si no está."""
        for item in self.results:
            if item.front == front and item.period == period:
                return item
        raise KeyError(f"el resultado no tiene el avance «{front}/{period}»")
