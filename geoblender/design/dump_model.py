# SPDX-License-Identifier: GPL-3.0-or-later
"""Los datos del destino del estéril (spec 031, T04; HU-031-1, HU-031-2; RF-031-01, 02, 06, 09, 15, 17, 18, 24; plan 031 §5.1, §5.2.2, §5.3.1 y §5.4 A1 a A13; ADR-0035).

**Lo define esta tarea y las demás no lo editan** (T05 a T11, T18 a T20 y T23 lo usan; HT-1 de las notas de ``tasks.md``): si una tarea posterior necesita un campo, para y lo avisa. Lo que entrega, todo
inmutable (``frozen``, ``slots``), sin ninguna cifra minera por defecto (lo que no se declara es ``None``) y sin tocar el proyecto:

- **El destino.** :class:`DumpKind` (``exterior`` o ``hole``) y :class:`DumpClosing` (``capacity`` o ``volume``), los textos de los parámetros ``kind`` y ``closing``; :class:`DumpSpec`, lo que la persona
  declara de un destino (``des.dump.{e}.<valor>``: :meth:`DumpSpec.values` y :meth:`DumpSpec.from_values`); :class:`DumpConfirmation`, lo que una persona **confirmó** de un tope superado (RF-031-06: quién,
  cuándo y por qué; como ``RampConfirmation`` de la 018).
- **Lo que se lee** (:class:`DumpJob`: todo lo leído y **nada del proyecto**, para calcular sin proyecto y reproducir; lo que ``PitJob`` a la 018): la rejilla, el apoyo, el perfil, el perímetro, las máscaras
  de la 012 (:class:`RestrictionZone` por zona), los sumideros, el apoyo y la excavación de cada periodo de un relleno de hueco (:class:`PeriodSurface`) y las confirmaciones. :class:`StageJob`, lo que
  necesita pedir el estado de unos destinos al final de unos periodos: sus :class:`DumpJob` y las filas del balance (:class:`StageRow`).
- **Lo que da el cálculo.** :class:`CapacityPoint` (un punto de la curva de capacidad, A3), :class:`Depression` (una depresión creada, A6), :class:`LostByZone` (lo que una zona le quita al destino, A5),
  :class:`DumpFinding` (un aviso con su lugar, que nunca corrige nada) y los resultados :class:`DumpOutcome` (un destino) y :class:`StageOutcome` (los estados), con :class:`StageGrid`, la rejilla de un
  estado escrita en su temporal.
- **Los códigos de error** de lo que el cálculo o la preparación no puede dar (:class:`DumpCode`) y de los avisos que dan los hallazgos (:class:`FindingCode`): su valor **es** el código de
  :mod:`design.messages`; el texto, en español y en inglés, y la gravedad son de ahí.

La validación al construir es de **tipos y de forma** (``TypeError`` si un valor no es de su tipo, ``ValueError`` si no es de su forma): **los rangos y los rechazos de la persona**, con su capa, su destino,
su campo y su valor, son de la preparación y de :func:`design.dump_domain.validate` (T05; RF-031-02), que necesitan ver el valor inválido para rechazarlo sin elegir otro por la persona. Un destino con
prioridad 0, un relleno de hueco sin cota máxima o un cierre a un volumen sin volumen **se construye** y lo rechaza quien valida. **Perezoso** (RNF-001-03): habilitar Geoblender no lo importa. Python puro
(nivel 8).
"""

from __future__ import annotations

import math
import numbers
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np

from ..core.content.encoder import ContentDigest
from ..core.provenance.figures import FigureSpec
from ..gis.grid import Grid
from .messages import MESSAGES, render
from .model import BenchProfile, _name_or_none, _real_or_none, _text
from .params import DUMP_CLOSINGS, DumpParam, entity_key, entity_params_of, min_crest_distance
from .preview import Notice
from .road_model import Parts, Point, Window, _label, _parts, _readonly, _real, _tuple_of, _window

__all__ = [
    "CONFIRMABLE",
    "METRICS",
    "STAGE_OUTPUTS",
    "CapacityPoint",
    "Depression",
    "DumpClosing",
    "DumpCode",
    "DumpConfirmation",
    "DumpFinding",
    "DumpJob",
    "DumpKind",
    "DumpOutcome",
    "DumpSpec",
    "FindingCode",
    "LostByZone",
    "PeriodSurface",
    "RestrictionZone",
    "StageGrid",
    "StageJob",
    "StageOutcome",
    "StageRow",
    "capacity_of",
]

METRICS: tuple[str, ...] = ("exact", "chamfer5")
"""Las métricas de la envolvente (como la 013; ADR-0014 §3; P-7): la euclídea exacta o el *chamfer* 5×5."""
STAGE_OUTPUTS: tuple[str, ...] = ("anchor_m", "shift_m", "area_m2", "height_max_m", "crown_m")
"""Lo que añade el cálculo a una :class:`StageRow` que pide el balance: el ancla del banco parcial, su desplazamiento δ, el área, la altura máxima y la cota de coronación (A4, A13)."""


# --- Los enumerados y los códigos de error ------------------------------------------------------------------------------


class DumpKind(StrEnum):
    """El tipo de un destino (RF-031-01): ``EXTERIOR`` (una escombrera fuera del hueco) o ``HOLE`` (un relleno de hueco, con su capacidad por periodo, RF-031-18). El texto del parámetro ``kind``."""

    EXTERIOR = "exterior"
    HOLE = "hole"


class DumpClosing(StrEnum):
    """Cómo se cierra un destino (RF-031-04, RF-031-05; H-18): ``CAPACITY`` (a su capacidad máxima) o ``VOLUME`` (a un volumen objetivo). El texto del parámetro ``closing``; lo decide una persona (ADR-0025 §5)."""

    CAPACITY = "capacity"
    VOLUME = "volume"


class DumpCode(StrEnum):
    """Los códigos de lo que la preparación o el cálculo de un destino no puede dar (RF-031-02, 05, 17, 18; plan 031 §5.4): un **rechazo** con la capa, el destino, el campo y el valor, sin elegir ningún valor
    por la persona. ``PERIMETER_CUT`` (se corta a sí mismo), ``PERIMETER_EMPTY`` (sin celdas con el centro dentro), ``PERIMETER_OUTSIDE`` (fuera de la rejilla), ``OVERLAP`` (dos destinos de la misma capa se solapan) y ``OVERLAP_LAYERS`` (de dos capas: las nombra las dos; T51, H3R-6),
    ``PROFILE_INCOMPLETE`` (el perfil no tiene h, α, B o ancla), ``PRIORITY_REPEATED``, ``CROWN_BELOW_SUPPORT``, ``CROWN_MISSING`` (un hueco sin cota máxima, H-9), ``CROWN_RANGE``, ``CLOSING_TARGET``
    (un cierre a un volumen sin volumen), ``SUPPORT_TIN``, ``CRS_MISMATCH``, ``HOLE_SUPPORT_MISSING`` (falta el apoyo de un periodo), ``CLOSE_OVER_CAPACITY``, ``CLOSE_DEAD_ZONE`` (H-11),
    ``CLOSE_NO_CONVERGENCE``, ``STAGE_OVER_CAPACITY`` y ``STAGE_BALANCE_MISSING``."""

    PERIMETER_CUT = "des.dump_perimeter_cut"
    PERIMETER_EMPTY = "des.dump_perimeter_empty"
    PERIMETER_OUTSIDE = "des.dump_perimeter_outside"
    OVERLAP = "des.dump_overlap"
    OVERLAP_LAYERS = "des.dump_overlap_layers"
    PROFILE_INCOMPLETE = "des.dump_profile_incomplete"
    PRIORITY_REPEATED = "des.dump_priority_repeated"
    CROWN_BELOW_SUPPORT = "des.dump_crown_below_support"
    CROWN_MISSING = "des.dump_crown_missing"
    CROWN_RANGE = "des.dump_crown_range"
    CLOSING_TARGET = "des.dump_closing_target"
    SUPPORT_TIN = "des.dump_support_tin"
    CRS_MISMATCH = "des.dump_crs_mismatch"
    HOLE_SUPPORT_MISSING = "des.dump_hole_support_missing"
    CLOSE_OVER_CAPACITY = "des.dump_close_over_capacity"
    CLOSE_DEAD_ZONE = "des.dump_close_dead_zone"
    CLOSE_NO_CONVERGENCE = "des.dump_close_no_convergence"
    STAGE_OVER_CAPACITY = "des.dump_stage_over_capacity"
    STAGE_BALANCE_MISSING = "des.dump_stage_balance_missing"


class FindingCode(StrEnum):
    """Los avisos que dan los hallazgos de un destino (RF-031-02, 06, 07, 08, 24; plan 031 §5.4): **un aviso**, nunca un error y nunca corrige nada. ``SPILL_OVERLAP`` (los derrames de dos destinos se
    solapan, H-13), ``CAP_AREA`` y ``CAP_VOLUME`` (un tope de magnitud superado, D-7), ``OUTSIDE_FILL`` (relleno sembrado fuera del perímetro más el derrame), ``CAP_UNSET`` (un tope sin declarar, no se
    comprueba), ``CREST_DEFAULT`` (la distancia mínima a la cresta es la berma: «sin confirmar», H-12), ``LOST_ZONE`` y ``LOST_ZONES_CAPPED`` (la capacidad que quitan las zonas, H-14),
    ``DEPRESSION`` (una depresión creada, D-5) y ``STAGE_OVER_CUT`` (un destino que pisa el corte de un periodo posterior, RF-031-24)."""

    SPILL_OVERLAP = "des.dump_spill_overlap"
    CAP_AREA = "des.dump_cap_area"
    CAP_VOLUME = "des.dump_cap_volume"
    OUTSIDE_FILL = "des.dump_outside_fill"
    CAP_UNSET = "des.dump_cap_unset"
    CREST_DEFAULT = "des.dump_crest_default"
    LOST_ZONE = "des.dump_lost_zone"
    LOST_ZONES_CAPPED = "des.dump_lost_zones_capped"
    DEPRESSION = "des.dump_depression"
    STAGE_OVER_CUT = "des.dump_stage_over_cut"


CONFIRMABLE: tuple[FindingCode, ...] = (FindingCode.CAP_AREA, FindingCode.CAP_VOLUME, FindingCode.OUTSIDE_FILL)
"""Los hallazgos con los que **no se crea el destino sin la confirmación** de una persona (RF-031-06): el área, el volumen o la siembra fuera del perímetro que pasan de su tope."""

_CONFIRMED_CAPS: Mapping[str, FindingCode] = {"area_m2": FindingCode.CAP_AREA, "volume_m3": FindingCode.CAP_VOLUME, "outside_m2": FindingCode.OUTSIDE_FILL}
"""El tope que confirma una :class:`DumpConfirmation` (``cap``) y el hallazgo que cubre."""


# --- Ayudantes de validación ---------------------------------------------------------------------------------------------


def _int(value: object, what: str) -> int:
    """``value`` como ``int``; :class:`TypeError` si no es un entero (un decimal, un texto o un booleano no lo son)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Integral):
        raise TypeError(f"{what} es un número entero, no {value!r}")
    return int(value)


def _finite(value: object, what: str) -> float:
    """``value`` como ``float`` finito; :class:`TypeError` si no es un número real y :class:`ValueError` si no es finito."""
    found = _real(value, what)
    if not math.isfinite(found):
        raise ValueError(f"{what} {value!r} no es finito")
    return found


def _finite_or_none(value: object, what: str) -> float | None:
    found = _real_or_none(value, what)
    if found is not None and not math.isfinite(found):
        raise ValueError(f"{what} {value!r} no es finito")
    return found


def _non_negative(value: object, what: str) -> float:
    found = _finite(value, what)
    if found < 0.0:
        raise ValueError(f"{what} es un número finito ≥ 0, no {value!r}")
    return found


def _point(value: object, what: str) -> Point:
    """``value`` como un punto absoluto ``(x, y)`` de dos reales finitos."""
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise TypeError(f"{what} es un punto (x, y), no {value!r}")
    return (_finite(value[0], f"la x de {what}"), _finite(value[1], f"la y de {what}"))


def _unique(items: Iterable[str], what: str) -> None:
    seen: set[str] = set()
    for item in items:
        if item in seen:
            raise ValueError(f"{what} se repite: {item!r}")
        seen.add(item)


def _dump_code(value: object, what: str) -> str:
    """``value`` si es el código de un destino (``DMP-001``); :class:`TypeError` si no es un texto y :class:`ValueError` si no es un código de entidad o es de otro tipo."""
    found = entity_params_of(value).kind  # type: ignore[arg-type]
    if found != "dump":
        raise ValueError(f"el código {value!r} no es el de {what} ({found})")
    return str(value)


def _choice(value: object, choices: Sequence[str], what: str) -> str:
    """``value`` como uno de ``choices`` (un texto); :class:`TypeError` si no es un texto y :class:`ValueError` si no es de la lista."""
    text = _text(value, what)
    if text not in choices:
        raise ValueError(f"{what} es uno de {', '.join(choices)}, no {value!r}")
    return text


# --- El destino: lo que se declara -----------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DumpSpec:
    """Lo que la persona declara de un destino (RF-031-01; plan 031 §5.2.2; ``des.dump.{e}.<valor>``): su ``code`` (``DMP-001``, inmutable), su ``name``, su ``kind`` (:class:`DumpKind`), la ``layer`` de
    perímetros, su ``priority`` (entero; **1 se rellena primero**, H-8), el ``profile`` (el código del perfil de banco de la 013), el derrame admitido (``spill_m``, m), el ``closing`` (:class:`DumpClosing`) y la
    ``metric`` de la envolvente. Opcionales (``None``: sin declarar y **sin valor por defecto**, D-6, D-7): la cota máxima de coronación (``max_crown_m``, obligatoria en un hueco, H-9), el volumen objetivo
    del cierre (``target_volume_m3``), los topes de área y de volumen (``max_area_m2``, ``max_volume_m3``, D-7), la distancia mínima del último banco parcial a la cresta (``min_crest_distance_m``, D-8: **sin
    valor es la berma del perfil**, :meth:`crest_distance`), la capa de sumideros (``sinks``, H-15) y los nombres de la superficie de partida (``start``) y de apoyo (``support``).

    **No tiene** ``protect`` ni ``guard_m``: un destino no declara restricción alguna (D-4, P-3). Solo se comprueban los **tipos** y los textos de las listas cerradas; los rangos y los rechazos con su capa,
    su destino, el campo y el valor son de :func:`design.dump_domain.validate` (T05), que necesita ver el valor inválido. :class:`TypeError` si un valor no es de su tipo y :class:`ValueError` si un texto no
    es de su lista."""

    code: str
    name: str
    kind: str
    layer: str
    priority: int
    profile: str
    spill_m: float
    closing: str
    metric: str
    max_crown_m: float | None = None
    target_volume_m3: float | None = None
    max_area_m2: float | None = None
    max_volume_m3: float | None = None
    min_crest_distance_m: float | None = None
    sinks: str | None = None
    start: str | None = None
    support: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "code", _dump_code(self.code, "un destino"))
        object.__setattr__(self, "name", _label(self.name, "el nombre de un destino"))
        object.__setattr__(self, "kind", DumpKind(_choice(self.kind, [item.value for item in DumpKind], "el tipo de un destino")))
        object.__setattr__(self, "layer", _label(self.layer, "la capa de un destino"))
        object.__setattr__(self, "priority", _int(self.priority, "la prioridad de un destino"))
        object.__setattr__(self, "profile", _label(self.profile, "el perfil de un destino"))
        object.__setattr__(self, "spill_m", _finite(self.spill_m, "el derrame de un destino"))
        object.__setattr__(self, "closing", DumpClosing(_choice(self.closing, DUMP_CLOSINGS, "el cierre de un destino")))
        object.__setattr__(self, "metric", _choice(self.metric, METRICS, "la métrica de un destino"))
        for attr in ("max_crown_m", "target_volume_m3", "max_area_m2", "max_volume_m3", "min_crest_distance_m"):
            object.__setattr__(self, attr, _finite_or_none(getattr(self, attr), f"«{attr}» del destino «{self.code}»"))
        for attr in ("sinks", "start", "support"):
            object.__setattr__(self, attr, _name_or_none(getattr(self, attr), f"«{attr}» del destino «{self.code}»"))

    @property
    def is_hole(self) -> bool:
        """Si es un relleno de hueco (con su capacidad por periodo, RF-031-18)."""
        return self.kind is DumpKind.HOLE

    @property
    def shown(self) -> str:
        """El nombre para una persona."""
        return self.name

    def crest_distance(self, berm_m: float) -> tuple[float, bool]:
        """La distancia mínima del último banco parcial a la cresta exterior (D-8, H-12) y si es **la berma del perfil** (HIPÓTESIS «sin confirmar»): ``(distancia, de_la_berma)``;
        :func:`design.params.min_crest_distance`."""
        return min_crest_distance(self.min_crest_distance_m, berm_m)

    def values(self) -> dict[str, Any]:
        """Cada valor del destino por su clave de parámetro (``des.dump.dmp_001.<valor>``; :func:`design.params.entity_key`) con su valor o ``None`` (sin declarar): lo que se escribe al crearlo y lo que
        :meth:`from_values` vuelve a leer."""
        found: dict[str, Any] = {}
        for param, attr in _SPEC_FIELDS.items():
            value = getattr(self, attr)
            found[entity_key(self.code, param)] = str(value) if isinstance(value, StrEnum) else value
        return found

    @classmethod
    def from_values(cls, code: str, values: Mapping[str, Any]) -> DumpSpec:
        """El destino ``code`` que dicen sus parámetros ``values`` por clave (lo que no está, o es ``None``, queda sin declarar). Lo obligatorio que falta es un error del programa (:class:`TypeError`):
        lo rechaza antes la preparación, con la capa, el destino, el campo y el valor."""
        read = {attr: values.get(entity_key(code, param)) for param, attr in _SPEC_FIELDS.items()}
        return cls(code, **read)


_SPEC_FIELDS: Mapping[DumpParam, str] = {
    DumpParam.NAME: "name", DumpParam.KIND: "kind", DumpParam.LAYER: "layer", DumpParam.PRIORITY: "priority", DumpParam.PROFILE: "profile", DumpParam.SPILL: "spill_m",
    DumpParam.CLOSING: "closing", DumpParam.METRIC: "metric", DumpParam.MAX_CROWN: "max_crown_m", DumpParam.TARGET_VOLUME: "target_volume_m3", DumpParam.MAX_AREA: "max_area_m2",
    DumpParam.MAX_VOLUME: "max_volume_m3", DumpParam.MIN_CREST: "min_crest_distance_m", DumpParam.SINKS: "sinks", DumpParam.START: "start", DumpParam.SUPPORT: "support",
}
"""Los valores del destino que lleva :class:`DumpSpec` y su campo (los de :class:`~design.params.DumpParam` salvo lo declarado después: ``supports``, ``discarded`` y ``reason``, que son de la entidad)."""


@dataclass(frozen=True, slots=True)
class DumpConfirmation:
    """Un tope de magnitud superado que una persona **confirmó** con su motivo (RF-031-06, D-7; lo que ``RampConfirmation`` es a la 018): el ``dump`` (su código), el tope (``cap``: ``area_m2``,
    ``volume_m3`` u ``outside_m2``: el área o el volumen del destino o el relleno sembrado fuera de su perímetro más el derrame), el valor confirmado (``value``, en la unidad del tope), el ``reason``,
    quién lo confirmó (``decided_by``) y cuándo (``decided_on``, UTC). Un recálculo la reutiliza solo si la cifra nueva no pasa de la confirmada (:meth:`covers`); si pasa, vuelve a pedirla."""

    dump: str
    cap: str
    value: float
    reason: str
    decided_by: str
    decided_on: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "dump", _dump_code(self.dump, "una confirmación"))
        object.__setattr__(self, "cap", _choice(self.cap, tuple(_CONFIRMED_CAPS), "el tope de una confirmación"))
        value = _finite(self.value, "el valor de una confirmación")
        if value <= 0.0:
            raise ValueError(f"el valor confirmado es un número finito positivo, no {self.value!r}")
        object.__setattr__(self, "value", value)
        for attr, what in (("reason", "el motivo de"), ("decided_by", "quién"), ("decided_on", "cuándo")):
            text = _text(getattr(self, attr), f"{what} la confirmación de un tope")
            if not text:
                raise ValueError(f"falta {what} la confirmación de un tope (no se anota una decisión sin decisor ni motivo)")
            object.__setattr__(self, attr, text)

    @property
    def finding(self) -> FindingCode:
        """El hallazgo que cubre."""
        return _CONFIRMED_CAPS[self.cap]

    def covers(self, value: float, tolerance: float = 0.0) -> bool:
        """Si la cifra ``value`` del recálculo entra en lo confirmado: no pasa de la confirmada más ``tolerance`` (en la unidad del tope)."""
        return _finite(value, "la cifra de un recálculo") <= self.value + _non_negative(tolerance, "la tolerancia")

    def settings(self) -> dict[str, Any]:
        """Lo que se anota en los ajustes de la operación (JSON)."""
        return {"dump": self.dump, "cap": self.cap, "value": self.value, "reason": self.reason, "decided_by": self.decided_by, "decided_on": self.decided_on}

    @classmethod
    def from_settings(cls, data: Mapping[str, Any]) -> DumpConfirmation:
        """La confirmación que dicen unos ``settings`` (:meth:`settings`); :class:`ValueError` si falta un campo (nombrándolo)."""
        missing = [key for key in ("dump", "cap", "value", "reason", "decided_by", "decided_on") if key not in data]
        if missing:
            raise ValueError(f"una confirmación de un tope lleva {', '.join(missing)}")
        return cls(data["dump"], data["cap"], data["value"], data["reason"], data["decided_by"], data["decided_on"])


# --- Lo que lee el cálculo (§5.3.1) --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class PeriodSurface:
    """Una superficie de un periodo (``period``: su código; ``surface``: float64 de la **rejilla entera**, ``NaN`` sin dato, de solo lectura; ``name``: su nombre, ``""`` si no tiene): el apoyo de un relleno
    de hueco en un periodo (RF-031-18, D-11) o la excavación de un periodo del plan de avances de la 022 (``res_exc_``, RF-031-24)."""

    period: str
    surface: np.ndarray
    name: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "period", _label(self.period, "el periodo de una superficie"))
        object.__setattr__(self, "name", _text(self.name, "el nombre de una superficie"))
        array = np.asarray(self.surface, dtype=np.float64)
        if array.ndim != 2 or 0 in array.shape:
            raise ValueError(f"la superficie del periodo «{self.period}» es de dos dimensiones, no de la forma {array.shape}")
        view = array.view()
        view.flags.writeable = False
        object.__setattr__(self, "surface", view)


@dataclass(frozen=True, slots=True, eq=False)
class RestrictionZone:
    """Una zona de las máscaras de la 012 dentro de un destino (RF-031-07; A5): su ``code`` (el de la restricción, ``MaskSet.zone``) y las celdas que ocupa (``mask``: booleana de la **rejilla entera**, de solo
    lectura). Con ella el destino ya no rellena ahí y da lo que le quita (:class:`LostByZone`)."""

    code: str
    mask: np.ndarray

    def __post_init__(self) -> None:
        object.__setattr__(self, "code", _label(self.code, "el código de una zona"))
        array = np.asarray(self.mask)
        if array.dtype != np.bool_ or array.ndim != 2 or 0 in array.shape:
            raise ValueError(f"las celdas de la zona «{self.code}» son una máscara booleana de dos dimensiones, no de tipo {array.dtype} y forma {array.shape}")
        view = array.view()
        view.flags.writeable = False
        object.__setattr__(self, "mask", view)


@dataclass(frozen=True, slots=True, eq=False)
class DumpJob:
    """Lo que necesita calcular un destino, ya leído y **sin nada del proyecto** (plan 031 §5.3.1; lo que ``PitJob`` a la 018): la ``spec``, la rejilla (``grid``), el apoyo (``support``, m, float64; ``NaN``, sin dato), el
    perfil de banco (``profile``: el de la 013), el perímetro (``perimeters``: las partes de los polígonos del destino, absolutas, float64; al menos una), las máscaras de la 012 como arrays booleanos de la
    rejilla entera (``fill_allowed``: el relleno admitido; ``untouchable``: los intocables) y sus ``zones`` (las «sin relleno», la balsa; :class:`RestrictionZone`), la capa de sumideros (``sinks``: partes de
    polígonos o ``None``), el apoyo de cada periodo de un relleno de hueco (``hole_supports``: :class:`PeriodSurface`, en el orden de los periodos; **la excavación de cada periodo**, completada con el terreno),
    el espesor mínimo (``min_thickness_m``: el de la 012, que es también la profundidad mínima de una depresión, P-9) y las confirmaciones de los topes (``confirmations``).

    **No lleva** ruta de fichero, conexión, proyecto ni versión: se calcula sin proyecto y se reproduce con el mismo resultado. Los arrays son de la **rejilla entera** y vistas de solo lectura.
    :class:`TypeError` o :class:`ValueError` (errores del programa: la preparación rechazó antes, con su capa, su destino, su campo y su valor) si un tipo no es el suyo, un array no es de la forma de la
    rejilla, el perfil no es el de la spec, un hueco no lleva apoyos por periodo, un exterior sí los lleva o un periodo, una zona o una confirmación se repite o es de otro destino."""

    spec: DumpSpec
    grid: Grid
    support: np.ndarray
    profile: BenchProfile
    perimeters: Parts
    fill_allowed: np.ndarray
    untouchable: np.ndarray
    zones: tuple[RestrictionZone, ...] = ()
    sinks: Parts | None = None
    hole_supports: tuple[PeriodSurface, ...] = ()
    min_thickness_m: float = 0.0
    confirmations: tuple[DumpConfirmation, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.spec, DumpSpec):
            raise TypeError(f"la spec de un destino es una DumpSpec, no {self.spec!r}")
        if not isinstance(self.grid, Grid):
            raise TypeError(f"la rejilla de un destino es un Grid, no {self.grid!r}")
        if not isinstance(self.profile, BenchProfile):
            raise TypeError(f"el perfil de un destino es un BenchProfile, no {self.profile!r}")
        if self.profile.code != self.spec.profile:
            raise ValueError(f"el perfil leído «{self.profile.code}» no es el del destino «{self.spec.code}» («{self.spec.profile}»)")
        shape = self.grid.shape
        object.__setattr__(self, "support", _readonly(self.support, shape, np.float64, "el apoyo"))
        for attr in ("fill_allowed", "untouchable"):
            object.__setattr__(self, attr, _readonly(getattr(self, attr), shape, np.bool_, f"la máscara «{attr}»"))
        object.__setattr__(self, "perimeters", _parts(self.perimeters, f"el perímetro del destino «{self.spec.code}»"))
        object.__setattr__(self, "zones", _tuple_of(self.zones, RestrictionZone, "las zonas de un destino"))
        _unique((item.code for item in self.zones), "el código de una zona")
        for zone in self.zones:
            if zone.mask.shape != shape:
                raise ValueError(f"las celdas de la zona «{zone.code}» son de la forma {zone.mask.shape}, no de la de la rejilla {shape}")
        if self.sinks is not None:
            object.__setattr__(self, "sinks", _parts(self.sinks, f"los sumideros del destino «{self.spec.code}»"))
        object.__setattr__(self, "hole_supports", _tuple_of(self.hole_supports, PeriodSurface, "los apoyos por periodo de un destino"))
        _unique((item.period for item in self.hole_supports), "el periodo de un apoyo")
        for item in self.hole_supports:
            if item.surface.shape != shape:
                raise ValueError(f"el apoyo del periodo «{item.period}» es de la forma {item.surface.shape}, no de la de la rejilla {shape}")
        if self.spec.is_hole and not self.hole_supports:
            raise ValueError(f"el relleno de hueco «{self.spec.code}» lleva el apoyo de cada periodo (RF-031-18)")
        if not self.spec.is_hole and self.hole_supports:
            raise ValueError(f"la escombrera exterior «{self.spec.code}» no lleva apoyos por periodo (son de un relleno de hueco)")
        object.__setattr__(self, "min_thickness_m", _non_negative(self.min_thickness_m, "el espesor mínimo"))
        object.__setattr__(self, "confirmations", _tuple_of(self.confirmations, DumpConfirmation, "las confirmaciones de un destino"))
        _unique((item.cap for item in self.confirmations), "el tope confirmado")
        for item in self.confirmations:
            if item.dump != self.spec.code:
                raise ValueError(f"la confirmación de «{item.dump}» no es del destino «{self.spec.code}»")

    @property
    def code(self) -> str:
        """El código del destino."""
        return self.spec.code

    @property
    def periods(self) -> tuple[str, ...]:
        """Los periodos con apoyo de un relleno de hueco, en su orden (vacío en una escombrera exterior)."""
        return tuple(item.period for item in self.hole_supports)

    def hole_support(self, period: str) -> PeriodSurface:
        """El apoyo del periodo ``period``; :class:`KeyError` si no está."""
        for item in self.hole_supports:
            if item.period == period:
                return item
        raise KeyError(f"el destino «{self.spec.code}» no tiene apoyo en el periodo «{period}»")

    def confirmation(self, cap: str) -> DumpConfirmation | None:
        """La confirmación del tope ``cap`` (``area_m2``, ``volume_m3`` u ``outside_m2``), o ``None`` si no la hay."""
        for item in self.confirmations:
            if item.cap == cap:
                return item
        return None


# --- Lo que da el cálculo ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CapacityPoint:
    """Un punto de la curva de capacidad de un destino (RF-031-04; A3; ``des_dcc_``): la cota de coronación (``level_m``, m), el volumen (``volume_m3``, m³) y el área (``area_m2``, m²) con la coronación en
    ella, la altura máxima (``height_max_m``, m) y el número de bancos (``benches``) y, en un relleno de hueco, el ``period`` al que corresponde (``""`` en una escombrera exterior). **CALCULADO**; valores
    finitos, el volumen, el área y la altura ≥ 0."""

    level_m: float
    volume_m3: float
    area_m2: float
    height_max_m: float
    benches: int
    period: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "level_m", _finite(self.level_m, "la cota de un punto de la curva"))
        for attr in ("volume_m3", "area_m2", "height_max_m"):
            object.__setattr__(self, attr, _non_negative(getattr(self, attr), f"«{attr}» de un punto de la curva"))
        benches = _int(self.benches, "los bancos de un punto de la curva")
        if benches < 0:
            raise ValueError(f"los bancos de un punto de la curva son ≥ 0, no {self.benches!r}")
        object.__setattr__(self, "benches", benches)
        object.__setattr__(self, "period", _text(self.period, "el periodo de un punto de la curva"))


def capacity_of(curve: Sequence[CapacityPoint], period: str = "") -> float:
    """La capacidad máxima de una curva (m³): el volumen de su último punto (de su periodo si lo lleva: **al final del periodo**, H-7); 0 si la curva no tiene puntos (un hueco **antes de excavar**, RF-031-18).
    :class:`ValueError` si ``period`` no es de ningún punto y la curva sí lleva periodos."""
    points = [item for item in curve if item.period == period]
    if not points:
        if any(item.period for item in curve):
            raise ValueError(f"la curva no tiene puntos del periodo «{period}»")
        return 0.0
    return points[-1].volume_m3


@dataclass(frozen=True, slots=True)
class Depression:
    """Una depresión cerrada **creada** por el destino (RF-031-08; A6; ``des_dfn_``): su área (``area_m2``, m², > 0), su volumen (``volume_m3``, m³ = Σ (PF − S)·A), la profundidad máxima
    (``depth_m``), su cota de desborde (``spill_level_m``, m: el máximo del nivel de llenado de la componente) y su lugar (``place``: la celda más baja; ``centroid``: el centroide; ``(x, y)`` absolutos).
    Un hallazgo: **nunca** añade un desagüe ni corrige la superficie (D-5)."""

    area_m2: float
    volume_m3: float
    depth_m: float
    spill_level_m: float
    place: Point
    centroid: Point

    def __post_init__(self) -> None:
        area = _finite(self.area_m2, "el área de una depresión")
        if area <= 0.0:
            raise ValueError(f"el área de una depresión es > 0, no {self.area_m2!r}")
        object.__setattr__(self, "area_m2", area)
        object.__setattr__(self, "volume_m3", _non_negative(self.volume_m3, "el volumen de una depresión"))
        object.__setattr__(self, "depth_m", _non_negative(self.depth_m, "la profundidad de una depresión"))
        object.__setattr__(self, "spill_level_m", _finite(self.spill_level_m, "la cota de desborde de una depresión"))
        object.__setattr__(self, "place", _point(self.place, "el lugar de una depresión"))
        object.__setattr__(self, "centroid", _point(self.centroid, "el centroide de una depresión"))


@dataclass(frozen=True, slots=True)
class LostByZone:
    """Lo que una zona de la 012 le quita a un destino (RF-031-07; A5, H-14): el ``zone`` (su código), el área de perímetro que ocupa (``area_m2``, m²), la capacidad que se pierde **si fuera la única**
    (``alone_m3``: el volumen sin zonas menos el de solo ella) y **además de las demás** (``marginal_m3``: el de las demás menos el de todas), y su lugar (``place``: la celda más cercana; ``centroid``).
    **Las dos no suman** entre zonas (H-14): se nombran así. Valores finitos ≥ 0."""

    zone: str
    area_m2: float
    alone_m3: float
    marginal_m3: float
    place: Point
    centroid: Point

    def __post_init__(self) -> None:
        object.__setattr__(self, "zone", _label(self.zone, "el código de una zona"))
        for attr in ("area_m2", "alone_m3", "marginal_m3"):
            object.__setattr__(self, attr, _non_negative(getattr(self, attr), f"«{attr}» de lo que quita una zona"))
        object.__setattr__(self, "place", _point(self.place, "el lugar de una zona"))
        object.__setattr__(self, "centroid", _point(self.centroid, "el centroide de una zona"))


@dataclass(frozen=True, slots=True)
class DumpFinding:
    """Un hallazgo de un destino (RF-031-06, 07, 08, 24; ``des_dfn_``): su ``code`` de :class:`FindingCode` (``des.dump_*``, **un aviso**: un hallazgo nunca es un error ni corrige nada), el ``dump`` (su
    código), el ``period`` (``""`` si no es de un periodo), su ``place`` (``(x, y)`` absolutos, float64: el que encuadra «Ir a»), el ``area_m2``, el ``volume_m3``, el ``value`` y el ``limit`` (la cifra y su tope,
    en la unidad del tope) que tenga, y los ``values`` de los marcadores de su texto (``dump`` es el nombre)."""

    code: str
    dump: str
    period: str = ""
    place: Point | None = None
    area_m2: float | None = None
    volume_m3: float | None = None
    value: float | None = None
    limit: float | None = None
    values: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "code", FindingCode(self.code).value)
        message = MESSAGES.get(self.code)
        if message is None or message.severity != "warning":
            raise ValueError(f"«{self.code}» no es el aviso de un hallazgo de un destino (des.dump_*, aviso)")
        object.__setattr__(self, "dump", _dump_code(self.dump, "un hallazgo"))
        object.__setattr__(self, "period", _text(self.period, "el periodo de un hallazgo"))
        if self.place is not None:
            object.__setattr__(self, "place", _point(self.place, "el lugar de un hallazgo"))
        for attr in ("area_m2", "volume_m3", "value", "limit"):
            object.__setattr__(self, attr, _finite_or_none(getattr(self, attr), f"«{attr}» de un hallazgo"))
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))

    @property
    def severity(self) -> str:
        """Siempre ``warning``."""
        return MESSAGES[self.code].severity

    @property
    def needs_confirmation(self) -> bool:
        """Si con él **no se crea el destino sin la confirmación** de una persona (RF-031-06)."""
        return FindingCode(self.code) in CONFIRMABLE

    def text(self, language: str = "es") -> str:
        """El hallazgo en ``language``."""
        return render(self.code, language=language, **self.values)


@dataclass(frozen=True, slots=True, eq=False)
class DumpOutcome:
    """El cálculo de un destino (RF-031-01 a 08; plan 031 §5.3.1; el último paso lo lleva): su ``code``, la ventana de trabajo de la rejilla (``window``: filas y columnas, **la caja del perímetro más el
    derrame más 3 celdas**), la superficie resultante en ella (``surface``, m, float64) y su huella (``footprint``: booleana, las celdas con relleno), la **curva de capacidad** (``curve``, A3), las
    depresiones creadas (``depressions``, A6), lo que quitan las zonas (``lost``, A5), los ``findings`` (con los topes superados, que **no se crean sin confirmación**), las ``figures``
    (CALCULADO, con su unidad y su ámbito ``{"dump": código}``: ``design.provenance.dump_figures``) y los ``notices`` (las notas). Los arrays son de la forma de la ventana y de solo lectura."""

    code: str
    window: Window
    surface: np.ndarray
    footprint: np.ndarray
    curve: tuple[CapacityPoint, ...] = ()
    depressions: tuple[Depression, ...] = ()
    lost: tuple[LostByZone, ...] = ()
    findings: tuple[DumpFinding, ...] = ()
    figures: tuple[FigureSpec, ...] = ()
    notices: tuple[Notice, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "code", _dump_code(self.code, "un cálculo"))
        window = _window(self.window)
        object.__setattr__(self, "window", window)
        shape = (window[0].stop - window[0].start, window[1].stop - window[1].start)
        object.__setattr__(self, "surface", _readonly(self.surface, shape, np.float64, "la superficie resultante"))
        object.__setattr__(self, "footprint", _readonly(self.footprint, shape, np.bool_, "la huella del destino"))
        object.__setattr__(self, "curve", _tuple_of(self.curve, CapacityPoint, "la curva de capacidad"))
        object.__setattr__(self, "depressions", _tuple_of(self.depressions, Depression, "las depresiones de un destino"))
        object.__setattr__(self, "lost", _tuple_of(self.lost, LostByZone, "lo que quitan las zonas"))
        object.__setattr__(self, "findings", _tuple_of(self.findings, DumpFinding, "los hallazgos de un destino"))
        object.__setattr__(self, "figures", _tuple_of(self.figures, FigureSpec, "las cifras de un destino"))
        object.__setattr__(self, "notices", _tuple_of(self.notices, Notice, "los avisos de un destino"))

    @property
    def capacity_m3(self) -> float:
        """La capacidad máxima (m³): el volumen del último punto de la curva (:func:`capacity_of`)."""
        return capacity_of(self.curve)

    @property
    def to_confirm(self) -> tuple[DumpFinding, ...]:
        """Los hallazgos con los que no se crea el destino sin confirmación (RF-031-06)."""
        return tuple(item for item in self.findings if item.needs_confirmation)


# --- El estado por periodo (A13) ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class StageRow:
    """El estado de un destino al final de un periodo (RF-031-17; A13; ``des_dsr_``): el ``dump`` (su código), el ``period`` y el volumen acumulado que le colocó el balance (``volume_m3``, m³ ≥ 0: la suma de
    lo colocado hasta ese periodo). **Lo pide el balance** con solo esos tres campos y **lo completa el cálculo** (:data:`STAGE_OUTPUTS`): el ancla del banco parcial (``anchor_m``), su desplazamiento δ
    hacia dentro (``shift_m``), el área (``area_m2``), la altura máxima (``height_max_m``) y la cota de coronación (``crown_m``); un destino **sin nada colocado** no da superficie y no los lleva."""

    dump: str
    period: str
    volume_m3: float
    anchor_m: float | None = None
    shift_m: float | None = None
    area_m2: float | None = None
    height_max_m: float | None = None
    crown_m: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "dump", _dump_code(self.dump, "un estado"))
        object.__setattr__(self, "period", _label(self.period, "el periodo de un estado"))
        object.__setattr__(self, "volume_m3", _non_negative(self.volume_m3, "el volumen acumulado de un estado"))
        for attr in STAGE_OUTPUTS:
            object.__setattr__(self, attr, _finite_or_none(getattr(self, attr), f"«{attr}» de un estado"))
        for attr in ("shift_m", "area_m2", "height_max_m"):
            found = getattr(self, attr)
            if found is not None and found < 0.0:
                raise ValueError(f"«{attr}» de un estado es ≥ 0, no {found!r}")

    @property
    def done(self) -> bool:
        """Si el cálculo ya la completó (tiene su superficie)."""
        return self.crown_m is not None

    @property
    def key(self) -> tuple[str, str]:
        """El destino y el periodo."""
        return self.dump, self.period


@dataclass(frozen=True, slots=True, eq=False)
class StageJob:
    """Lo que necesita pedir el estado de unos destinos al final de unos periodos (``des.dump_stage``, A13; plan 031 §5.3.1), ya leído y **sin nada del proyecto**: los destinos (``dumps``: sus
    :class:`DumpJob`, de la misma rejilla), las filas del balance (``rows``: :class:`StageRow` con solo el destino, el periodo y el volumen acumulado; la tabla ``res_bal_`` que recibe de ``bl``, porque ``design``
    no importa ``reserves``), los periodos del balance en su orden (``periods``) y, si la versión tiene un plan de avances de la 022, la excavación de cada periodo (``excavations``: :class:`PeriodSurface`,
    ``res_exc_``; RF-031-24: sin plan, nada que comprobar). ``period_names``: el nombre que la persona dio a cada periodo (código → nombre; **solo para lo que se le dice**, UI-08: ninguna cifra ni nada guardado
    depende de él; sin nombre, :meth:`shown_period` da el código). Nunca modifica ninguna superficie de entrada.

    :class:`TypeError` o :class:`ValueError` (errores del programa: la preparación rechazó antes) si un tipo no es el suyo, un destino se repite o es de otra rejilla, una fila es de un destino o de un
    periodo que no están, una fila se repite o una excavación es de un periodo que no está o no es de la forma de la rejilla."""

    dumps: tuple[DumpJob, ...]
    rows: tuple[StageRow, ...]
    periods: tuple[str, ...]
    excavations: tuple[PeriodSurface, ...] = ()
    period_names: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "period_names", MappingProxyType({str(code): str(name) for code, name in dict(self.period_names).items()}))
        object.__setattr__(self, "dumps", _tuple_of(self.dumps, DumpJob, "los destinos de un estado"))
        if not self.dumps:
            raise ValueError("el estado se pide de al menos un destino")
        _unique((item.code for item in self.dumps), "el destino de un estado")
        grid = self.dumps[0].grid
        for item in self.dumps[1:]:
            if item.grid != grid:
                raise ValueError(f"el destino «{item.code}» es de otra rejilla que «{self.dumps[0].code}»: los estados comparten la del proyecto")
        object.__setattr__(self, "periods", tuple(_label(item, "un periodo del balance") for item in self.periods))
        _unique(self.periods, "el periodo del balance")
        object.__setattr__(self, "rows", _tuple_of(self.rows, StageRow, "las filas del balance"))
        _unique((f"{item.dump}/{item.period}" for item in self.rows), "la fila del balance")
        codes = {item.code for item in self.dumps}
        for row in self.rows:
            if row.dump not in codes:
                raise ValueError(f"la fila del balance de «{row.dump}» no es de un destino del estado")
            if row.period not in self.periods:
                raise ValueError(f"la fila del balance de «{row.dump}» es del periodo «{row.period}», que no es de los periodos del balance")
        object.__setattr__(self, "excavations", _tuple_of(self.excavations, PeriodSurface, "las excavaciones de un estado"))
        _unique((item.period for item in self.excavations), "el periodo de una excavación")
        for item in self.excavations:
            if item.period not in self.periods:
                raise ValueError(f"la excavación del periodo «{item.period}» no es de un periodo del balance")
            if item.surface.shape != grid.shape:
                raise ValueError(f"la excavación del periodo «{item.period}» es de la forma {item.surface.shape}, no de la de la rejilla {grid.shape}")

    @property
    def grid(self) -> Grid:
        """La rejilla de los destinos."""
        return self.dumps[0].grid

    def dump(self, code: str) -> DumpJob:
        """El destino de código ``code``; :class:`KeyError` si no está."""
        for item in self.dumps:
            if item.code == code:
                return item
        raise KeyError(f"el estado no tiene el destino «{code}»")

    def shown_period(self, code: str) -> str:
        """El periodo de código ``code`` como se le dice a la persona: su nombre (``period_names``) o, sin él, el código."""
        return self.period_names.get(code) or code

    def later_periods(self, period: str) -> tuple[str, ...]:
        """Los periodos **posteriores** a ``period`` (RF-031-24), en su orden; :class:`ValueError` si no es del balance."""
        if period not in self.periods:
            raise ValueError(f"«{period}» no es un periodo del balance")
        return self.periods[self.periods.index(period) + 1:]


@dataclass(frozen=True, slots=True)
class StageGrid:
    """La superficie de un destino en un periodo, ya escrita **entera en su temporal** (``path``; la pone en su sitio quien confirma) con su hash de contenido (``digest``) y su ``window`` (la ventana del
    destino con ``NaN`` fuera: ≈ 1 a 4 MB en lugar de 15 MB, P-4; papel ``dump_stage``): el ``dump`` y el ``period``."""

    dump: str
    period: str
    window: Window
    path: Path
    digest: ContentDigest

    def __post_init__(self) -> None:
        object.__setattr__(self, "dump", _dump_code(self.dump, "una rejilla de estado"))
        object.__setattr__(self, "period", _label(self.period, "el periodo de una rejilla de estado"))
        object.__setattr__(self, "window", _window(self.window))
        object.__setattr__(self, "path", Path(self.path))


@dataclass(frozen=True, slots=True, eq=False)
class StageOutcome:
    """El resultado de pedir el estado de unos destinos (A13; el último paso lo lleva): las filas completas (``rows``: :class:`StageRow` con :data:`STAGE_OUTPUTS`, las de un destino sin nada colocado, sin ellos),
    las rejillas escritas en sus temporales (``grids``), los hallazgos (``findings``: un destino que pisa el corte de un periodo posterior, RF-031-24; **nunca** declara restricciones ni cambia la excavación),
    las ``figures`` (``des.stage_*`` con ``{"dump": …, "period": …}``) y los ``notices`` (las notas)."""

    rows: tuple[StageRow, ...]
    grids: tuple[StageGrid, ...] = ()
    findings: tuple[DumpFinding, ...] = ()
    figures: tuple[FigureSpec, ...] = ()
    notices: tuple[Notice, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "rows", _tuple_of(self.rows, StageRow, "las filas de un estado"))
        _unique((f"{item.dump}/{item.period}" for item in self.rows), "la fila de un estado")
        object.__setattr__(self, "grids", _tuple_of(self.grids, StageGrid, "las rejillas de un estado"))
        _unique((f"{item.dump}/{item.period}" for item in self.grids), "la rejilla de un estado")
        object.__setattr__(self, "findings", _tuple_of(self.findings, DumpFinding, "los hallazgos de un estado"))
        object.__setattr__(self, "figures", _tuple_of(self.figures, FigureSpec, "las cifras de un estado"))
        object.__setattr__(self, "notices", _tuple_of(self.notices, Notice, "los avisos de un estado"))

    def row(self, dump: str, period: str) -> StageRow:
        """La fila del destino ``dump`` en el periodo ``period``; :class:`KeyError` si no está."""
        for item in self.rows:
            if item.key == (dump, period):
                return item
        raise KeyError(f"el resultado no tiene el estado de «{dump}» en «{period}»")
