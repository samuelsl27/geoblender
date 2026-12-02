# SPDX-License-Identifier: GPL-3.0-or-later
"""El modelo de las fases (spec 022, T05; HU-022-1; RF-022-01 a 07; plan 022 §5.1, §5.3.1 y §5.4 A1 a A6; ADR-0034).

**Lo define esta tarea y las demás no lo editan** (T06 a T10 y T26 a T28 lo usan): los datos de una partición del recinto en fases como datos puros de Python con numpy
(nivel 9: ni una consulta, ni un proyecto, ni una coordenada escrita en una regla).

**Lo que entra** (:class:`PhasesJob`, todo lo leído y nada del proyecto, para probar el cálculo sin proyecto y reproducirlo, como ``PitJob`` a la 018): el
recinto (los polígonos de ``reserves.polygons``, absolutos), las marcas (:class:`PhaseMark`: un nombre, un orden —la prioridad: gana el menor—, un papel de texto,
si cuenta para la producción, si es «el resto» y su geometría, que es un polígono, puntos o líneas), las reglas (:class:`PhaseRules`: las cinco medidas de D-6 y el paso de
la malla; **ninguna con valor por defecto**: una regla es una medida en metros, nunca una coordenada) y el paso de la malla, que es el de la rejilla del proyecto
(P-4). La ventana de la malla de la partición es la caja del recinto más :data:`MARGIN_CELLS` celdas por cada lado, alineada con la rejilla del proyecto
(``gis.grid.aligned_grid``).

**Lo que sale de las reglas en la malla** (:class:`Assignment`; T05 y T06): la etiqueta de cada celda (``labels``, ``int32``: 0 ninguna y ``k`` la fase ``specs[k − 1]``,
con las fases **por orden de prioridad**), la máscara del recinto, las fases y los hallazgos (:class:`PhaseFinding`). **Los hallazgos que son un error**
(``res.phase_unassigned``, ``res.phase_sliver``; :attr:`PhaseFinding.blocking`) **impiden crear la partición** (:attr:`Assignment.creatable`, RF-022-01, RF-022-03):
se listan y no se asignan por su cuenta.

**Lo que sale de vectorizar** (:class:`Partition`; T07 a T09): las fases con su geometría (:class:`Phase`: polígonos con huecos), su área y su perímetro **calculados de la
geometría** (nunca leídos de un atributo, RF-022-07), los vértices numerados (:class:`VertexRow`) y el área que gana o pierde cada fase al simplificar o reparar
(:class:`PhaseGain`). **Los campos de lo que llenan T07 a T10 están vacíos hasta entonces.**

Los marcadores de los mensajes (``res.phase_*``) llegan ya escritos: las áreas, con :func:`core.i18n.format_number` y el lugar con :func:`place_text`.
"""

from __future__ import annotations

import math
import numbers
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

import numpy as np

from ..core.georef import Window
from ..core.i18n import format_number
from ..gis.grid import Grid, aligned_grid, validate_step
from .messages import MESSAGES, ResError, render
from .params import PhaseParam, phase_key
from .polygons import Polygon

__all__ = [
    "BLOCKING_CODES",
    "FINDING_CODES",
    "KINDS",
    "LABEL_NONE",
    "MARGIN_CELLS",
    "MODES",
    "Assignment",
    "Partition",
    "Phase",
    "PhaseFinding",
    "PhaseGain",
    "PhaseMark",
    "PhaseRules",
    "PhaseSpec",
    "PhasesJob",
    "VertexRow",
    "place_text",
]

KINDS: tuple[str, ...] = ("polygon", "point", "line")
"""La geometría de una marca (RF-022-01): un polígono, puntos o líneas."""
MODES: tuple[str, ...] = ("rules", "repair")
"""Cómo se hace una partición: aplicando las reglas a las marcas o reparando una capa dibujada (RF-022-05)."""
LABEL_NONE = 0
"""La etiqueta de una celda sin fase (o fuera del recinto)."""
MARGIN_CELLS = 3
"""Las celdas que la ventana de la malla se extiende fuera de la caja del recinto (A1, A2)."""

FINDING_CODES: tuple[str, ...] = tuple(sorted(code for code in MESSAGES if code.startswith("res.phase_")))
"""Los códigos de ``reserves.messages`` que puede llevar un :class:`PhaseFinding` (los ``res.phase_*``)."""
BLOCKING_CODES: tuple[str, ...] = tuple(code for code in FINDING_CODES if MESSAGES[code].severity == "error")
"""Los que son un error: no se crea la partición con ellos (``res.phase_unassigned``, ``res.phase_sliver``…)."""

_CODE = re.compile(r"[a-z][a-z0-9_]*")


# --- Lo genérico ---------------------------------------------------------------------------------------------------------------------


def _text(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{what} es un texto, no {value!r}")
    return value


def _integer(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, numbers.Integral):
        raise TypeError(f"{what} es un entero, no {value!r}")
    return int(value)


def _optional_real(value: object, what: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{what} es un número real, no {value!r}")
    found = float(value)
    if not math.isfinite(found):
        raise ValueError(f"{what} {value!r} no es finito")
    return found


def _frozen(array: np.ndarray) -> np.ndarray:
    """``array`` de solo lectura (una copia si se podía escribir: el original no se toca)."""
    if array.flags.writeable:
        array = array.copy()
        array.flags.writeable = False
    return array


def _points(value: object, minimum: int, what: str) -> np.ndarray:
    """``value`` como array ``(k, 2)`` float64 finito de al menos ``minimum`` filas, **de solo lectura**."""
    found = np.asarray(value, dtype=np.float64)
    if found.ndim != 2 or found.shape[1] < 2 or found.shape[0] < minimum:
        raise ValueError(f"{what}: se esperan al menos {minimum} puntos (k, 2), no una forma {found.shape}")
    found = found[:, :2]
    if not np.isfinite(found).all():
        raise ValueError(f"{what} tiene coordenadas no finitas")
    return _frozen(np.ascontiguousarray(found))


def place_text(x: float, y: float) -> str:
    """Un lugar como lo lee una persona en el mensaje de un hallazgo: ``X, Y`` absolutas con dos decimales."""
    return f"{format_number(x, 2)}, {format_number(y, 2)}"


# --- Las marcas, las reglas y las fases -------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PhaseSpec:
    """Lo que dice la persona de una fase (RF-022-01): su ``name``, su ``order`` (la prioridad: gana el menor), su ``role`` (texto: explotación, restauración,
    acopio…), si ``counts`` para la producción (D-15) y si es ``rest`` («el resto»: a lo sumo una por partición, H-3)."""

    name: str
    order: int
    role: str = ""
    counts: bool = True
    rest: bool = False

    def __post_init__(self) -> None:
        if not _text(self.name, "el nombre de una fase").strip():
            raise ValueError("el nombre de una fase no está vacío")
        _integer(self.order, "el orden de una fase")
        _text(self.role, "el papel de una fase")
        for attr in ("counts", "rest"):
            if not isinstance(getattr(self, attr), bool):
                raise TypeError(f"«{attr}» de una fase es un booleano, no {getattr(self, attr)!r}")


@dataclass(frozen=True, slots=True, eq=False)
class PhaseMark:
    """Una marca de fase: su ``name``, ``order``, ``role``, ``counts`` y ``rest`` (como :class:`PhaseSpec`), su ``kind`` (``polygon``, ``point`` o ``line``) y su
    geometría ``parts`` en coordenadas **absolutas** float64 (arrays ``(k, 2)``, copiados **de solo lectura**: la capa de marcas nunca se modifica):

    * ``polygon``: los anillos de **un** polígono (el primero, el exterior; los demás, sus huecos; en cualquier sentido);
    * ``point``: uno o más puntos (cada parte, ``(m, 2)``);
    * ``line``: una o más líneas (cada parte, ``(k, 2)`` con ``k ≥ 2``).

    Sin ``parts`` una fase no marca nada: solo puede recibir lo que le toque (la del papel «resto»)."""

    name: str
    order: int
    role: str = ""
    counts: bool = True
    rest: bool = False
    kind: str = "polygon"
    parts: tuple[np.ndarray, ...] = ()

    def __post_init__(self) -> None:
        self.spec  # noqa: B018 — valida nombre, orden, papel y marcas
        if self.kind not in KINDS:
            raise ValueError(f"la clase de una marca es una de {', '.join(KINDS)}, no {self.kind!r}")
        minimum = {"polygon": 3, "point": 1, "line": 2}[self.kind]
        object.__setattr__(self, "parts",
                           tuple(_points(part, minimum, f"la marca «{self.name}»") for part in self.parts))

    @property
    def spec(self) -> PhaseSpec:
        """Lo que dice la persona de su fase."""
        return PhaseSpec(self.name, self.order, self.role, self.counts, self.rest)


@dataclass(frozen=True, slots=True)
class PhaseRules:
    """Las reglas de asignación de una partición, **sin valor por defecto** (D-6, HIPÓTESIS; RF-022-02): ``dilation_m`` (la dilatación de cada marca), ``extension_m``
    (hasta el límite), ``min_width_m`` (la franja contra el límite y la astilla más estrechas), ``min_area_m2`` (el resto y la astilla más pequeños), ``simplify_m`` (la
    tolerancia de la simplificación) y ``step_m`` (el paso de la malla de la partición). Todo son **medidas**: nunca una coordenada escrita. Una regla sin valor es ``None``."""

    dilation_m: float | None = None
    extension_m: float | None = None
    min_width_m: float | None = None
    min_area_m2: float | None = None
    simplify_m: float | None = None
    step_m: float | None = None

    def __post_init__(self) -> None:
        for param in PhaseParam:
            value = _optional_real(getattr(self, param.value), f"la regla «{param.value}»")
            object.__setattr__(self, param.value, value)
            if value is not None and (value < 0.0 if param in (PhaseParam.DILATION, PhaseParam.EXTENSION) else value <= 0.0):
                raise ValueError(f"la regla «{param.value}» está fuera de su rango: {value!r}")

    def missing(self, *names: str) -> tuple[str, ...]:
        """De ``names`` (o de todas si no se dan), las reglas que no tienen valor."""
        chosen = names or tuple(param.value for param in PhaseParam)
        return tuple(name for name in chosen if getattr(self, PhaseParam(name).value) is None)

    def require(self, partition: str, *names: str) -> None:
        """``res.phase_param_missing`` con la primera de ``names`` que no tiene valor (no hay valor por defecto)."""
        for name in self.missing(*names):
            raise ResError("res.phase_param_missing", obj=f"Partición de fases «{partition}»", field=name,
                           value=phase_key(partition, name), partition=partition)


# --- Los hallazgos ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PhaseFinding:
    """Un hallazgo de las fases (RF-022-01, 03, 04): su ``code`` de ``reserves.messages`` (``res.phase_*``), la fase (``phase``, y ``other`` si hay otra), su ``place``
    (``(x, y)`` absolutos float64: el que encuadra «Ir a»), su ``area_m2`` y su ``width_m`` (los que tenga) y los ``values`` de los marcadores de su texto (ya escritos).
    Es **un error** o **un aviso** según el mensaje: con un error (:attr:`blocking`) no se crea la partición (lo no asignado, la astilla); un hallazgo nunca corrige nada."""

    code: str
    phase: str = ""
    other: str = ""
    place: tuple[float, float] | None = None
    area_m2: float | None = None
    width_m: float | None = None
    values: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.code not in FINDING_CODES:
            raise ValueError(f"«{self.code}» no es un hallazgo de las fases (res.phase_*)")
        _text(self.phase, "la fase de un hallazgo")
        _text(self.other, "la otra fase de un hallazgo")
        if self.place is not None:
            x, y = self.place
            object.__setattr__(self, "place", (float(x), float(y)))
        for attr in ("area_m2", "width_m"):
            object.__setattr__(self, attr, _optional_real(getattr(self, attr), f"«{attr}» de un hallazgo"))
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))

    @property
    def severity(self) -> str:
        """``error`` o ``warning``, la del mensaje."""
        return MESSAGES[self.code].severity

    @property
    def blocking(self) -> bool:
        """Si impide crear la partición (un error)."""
        return self.severity == "error"

    def text(self, language: str = "es") -> str:
        """El hallazgo en ``language``."""
        return render(self.code, language=language, **self.values)


# --- Lo que sale de las reglas en la malla -----------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class Assignment:
    """El resultado de las reglas en la malla (A1): ``grid`` (la ventana de la partición, a paso ``step_m``), ``labels`` (``int32`` de la forma de la malla, de solo
    lectura: :data:`LABEL_NONE` ninguna y ``k`` la fase ``specs[k − 1]``), ``enclosure`` (``bool``: las celdas del recinto, con la fracción de su área dentro ≥ 0,5),
    ``specs`` (las fases **por orden de prioridad**: menor ``order`` primero y, a igual orden, por nombre) y los ``findings``."""

    grid: Grid
    labels: np.ndarray
    enclosure: np.ndarray
    specs: tuple[PhaseSpec, ...]
    step_m: float
    findings: tuple[PhaseFinding, ...] = ()

    def __post_init__(self) -> None:
        for name in ("labels", "enclosure"):
            array = getattr(self, name)
            if array.shape != self.grid.shape:
                raise ValueError(f"«{name}» es de la forma {array.shape}, no de la de la malla {self.grid.shape}")
            object.__setattr__(self, name, _frozen(array))
        object.__setattr__(self, "specs", tuple(self.specs))
        object.__setattr__(self, "findings", tuple(self.findings))

    @property
    def creatable(self) -> bool:
        """Si se puede crear la partición: ningún hallazgo es un error (RF-022-01, RF-022-03)."""
        return not any(finding.blocking for finding in self.findings)

    @property
    def cells(self) -> np.ndarray:
        """Las celdas de cada fase (``int64``, en el orden de ``specs``)."""
        return np.bincount(self.labels.ravel(), minlength=len(self.specs) + 1)[1:].astype(np.int64)

    @property
    def areas_m2(self) -> np.ndarray:
        """El área de cada fase en la malla (``float64``, en el orden de ``specs``: celdas × el área de la celda)."""
        return self.cells.astype(np.float64) * self.grid.cell_area

    def label_of(self, name: str) -> int:
        """La etiqueta de la fase ``name`` (``KeyError`` si no está)."""
        for number, spec in enumerate(self.specs, start=1):
            if spec.name == name:
                return number
        raise KeyError(name)


# --- Lo que sale de vectorizar ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class VertexRow:
    """Un vértice replanteable (RF-022-07, A5): su ``number`` global y único (el mismo en las fases que lo comparten), la ``phase``, su posición ``index`` en el anillo
    de esa fase y sus coordenadas absolutas ``x`` e ``y`` (float64)."""

    number: int
    phase: str
    index: int
    x: float
    y: float


@dataclass(frozen=True, slots=True)
class PhaseGain:
    """El área que gana o pierde una fase al simplificar o reparar (RF-022-05, 06): ``before_m2`` y ``after_m2``."""

    phase: str
    before_m2: float
    after_m2: float

    @property
    def gain_m2(self) -> float:
        """Lo que gana (positivo) o pierde (negativo), en m²."""
        return self.after_m2 - self.before_m2

    @property
    def gain_pct(self) -> float:
        """Lo que gana o pierde, en % de su área anterior (0 si no tenía)."""
        return 100.0 * self.gain_m2 / self.before_m2 if self.before_m2 else 0.0


@dataclass(frozen=True, slots=True, eq=False)
class Phase:
    """Una fase con su geometría (T07 en adelante): su ``spec``, sus ``polygons`` (cada uno, sus anillos ABSOLUTOS float64: el exterior antihorario y los huecos
    horarios), su ``area_m2`` y su ``perimeter_m`` **calculados de la geometría** (nunca de un atributo, RF-022-07) y sus ``vertices`` numerados (T09)."""

    spec: PhaseSpec
    polygons: tuple[tuple[np.ndarray, ...], ...] = ()
    area_m2: float | None = None
    perimeter_m: float | None = None
    vertices: tuple[VertexRow, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "polygons", tuple(tuple(_points(ring, 3, f"la fase «{self.spec.name}»") for ring in rings)
                                                  for rings in self.polygons))
        for attr in ("area_m2", "perimeter_m"):
            object.__setattr__(self, attr, _optional_real(getattr(self, attr), f"«{attr}» de una fase"))
        object.__setattr__(self, "vertices", tuple(self.vertices))

    @property
    def name(self) -> str:
        """El nombre de la fase."""
        return self.spec.name


@dataclass(frozen=True, slots=True, eq=False)
class Partition:
    """Una partición del recinto en fases (RF-022-01): sus ``phases`` por orden de prioridad (con su geometría, área, perímetro y vértices), el ``step_m`` de la malla
    de la que sale (``None`` si es de una capa dibujada y reparada en vectores), las reglas que se aplicaron (``rules``), los ``gains`` de cada fase al simplificar o
    reparar (:class:`PhaseGain`) y los ``findings`` (avisos que acompañan a la partición: una partición con un error no existe)."""

    phases: tuple[Phase, ...]
    step_m: float | None = None
    rules: PhaseRules = field(default_factory=PhaseRules)
    gains: tuple[PhaseGain, ...] = ()
    findings: tuple[PhaseFinding, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "phases", tuple(self.phases))
        object.__setattr__(self, "gains", tuple(self.gains))
        object.__setattr__(self, "findings", tuple(self.findings))
        if any(finding.blocking for finding in self.findings):
            raise ValueError("una partición no puede llevar un hallazgo que es un error: no se crea")
        names = [phase.name for phase in self.phases]
        if len(set(names)) != len(names):
            raise ValueError("dos fases de la partición se llaman igual")

    @property
    def area_m2(self) -> float:
        """La suma de las áreas de las fases (las de su geometría; ``ValueError`` si alguna aún no la tiene)."""
        if any(phase.area_m2 is None for phase in self.phases):
            raise ValueError("una fase no tiene aún su área")
        return float(sum(phase.area_m2 for phase in self.phases))  # type: ignore[misc]


# --- Lo que entra --------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class PhasesJob:
    """Todo lo que necesita calcular una partición, ya leído y **sin nada del proyecto** (como ``PitJob``): ``code`` (el código inmutable de la partición, el de sus
    parámetros ``res.phases.{c}.…``), ``layer`` (el nombre de la capa de marcas, para los mensajes), el ``enclosure`` (los polígonos del recinto: el perímetro de actuación
    de la 012 o el que se elija; absolutos), las ``marks``, las ``rules``, ``step_m`` (el paso de la malla, el de la rejilla del proyecto: P-4) y el ``mode``.

    Se rechazan al crearlo (nada se calcula): dos fases con el mismo nombre (``res.phase_name_duplicate``), **más de una con el papel «resto»** (``res.phase_rest_many``, H-3) y
    un paso que no es de rejilla (``gis.step_invalid``)."""

    code: str
    layer: str
    enclosure: tuple[Polygon, ...]
    marks: tuple[PhaseMark, ...]
    rules: PhaseRules
    step_m: float
    mode: str = "rules"

    def __post_init__(self) -> None:
        if not _CODE.fullmatch(_text(self.code, "el código de una partición")):
            raise ValueError(f"el código de una partición es [a-z][a-z0-9_]*, no {self.code!r}")
        _text(self.layer, "el nombre de la capa de marcas")
        enclosure = tuple(self.enclosure)
        if not enclosure or not all(isinstance(part, Polygon) for part in enclosure):
            raise ValueError("el recinto son uno o más polígonos")
        object.__setattr__(self, "enclosure", enclosure)
        marks = tuple(self.marks)
        for mark in marks:
            if not isinstance(mark, PhaseMark):
                raise TypeError(f"una marca es un PhaseMark, no {mark!r}")
        object.__setattr__(self, "marks", marks)
        if not isinstance(self.rules, PhaseRules):
            raise TypeError(f"las reglas son un PhaseRules, no {self.rules!r}")
        if self.mode not in MODES:
            raise ValueError(f"el modo de una partición es uno de {', '.join(MODES)}, no {self.mode!r}")
        step = _optional_real(self.step_m, "el paso de la malla")
        if step is None:
            raise TypeError("el paso de la malla es un número real")
        validate_step(step)
        object.__setattr__(self, "step_m", step)
        seen: set[str] = set()
        for mark in marks:
            if mark.name in seen:
                raise ResError("res.phase_name_duplicate", obj=f"Capa de marcas «{self.layer}»", field="name", value=mark.name)
            seen.add(mark.name)
        rest = [mark.name for mark in self.ordered if mark.rest]
        if len(rest) > 1:
            raise ResError("res.phase_rest_many", obj=f"Capa de marcas «{self.layer}»", field="rest", value=len(rest),
                           phases=", ".join(rest))

    @property
    def ordered(self) -> tuple[PhaseMark, ...]:
        """Las marcas **por orden de prioridad**: menor ``order`` primero y, a igual orden, por nombre (P-14: el desempate se fija)."""
        return tuple(sorted(self.marks, key=lambda mark: (mark.order, mark.name)))

    @property
    def specs(self) -> tuple[PhaseSpec, ...]:
        """Las fases por orden de prioridad."""
        return tuple(mark.spec for mark in self.ordered)

    def grid(self) -> Grid:
        """La ventana de la malla de la partición: la caja del recinto más :data:`MARGIN_CELLS` celdas por cada lado, alineada con la rejilla del proyecto (A1)."""
        rings: Iterable[Any] = (ring for part in self.enclosure for ring in part.rings)
        points = np.concatenate([np.asarray(ring, dtype=np.float64)[:, :2] for ring in rings])
        margin = MARGIN_CELLS * self.step_m
        low, high = points.min(axis=0), points.max(axis=0)
        return aligned_grid(Window(float(low[0] - margin), float(low[1] - margin), float(high[0] + margin), float(high[1] + margin)),
                            self.step_m)

