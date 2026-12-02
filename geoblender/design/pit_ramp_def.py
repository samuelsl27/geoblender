# SPDX-License-Identifier: GPL-3.0-or-later
"""La definición de rampa de la corta (spec 018, T04; HU-018-3; RF-018-15; plan 018 §5.1, §5.2.2 y §5.2.3; ADR-0027; RF-017-07,
RF-009-24, RF-008-01).

Una definición de rampa son **dos cosas**, como la roseta (:mod:`design.pit_rose`): su fila en la tabla del proyecto ``des_pit_ramp``
(:data:`TABLE`: ``code`` inmutable, ``name``, quién y cuándo; ni un valor) y sus valores, que son parámetros de ``core.params``
(``des.pitramp.{q}.<valor>``, :mod:`design.params`): el tipo (``spiral`` o ``zigzag``), el sentido (``cw`` o ``ccw``), el punto de inicio
(``start``: la capa y la entidad, o el banco), la pendiente de diseño ``gradient_pct`` *g* (%; el plan y la spec 018 la llaman con otra palabra inglesa, que el
glosario §14 reserva a la ley: errata a corregir en la documentación), el perfil de pista de la 017 (``road_profile``, su código: de él salen el ancho
de la sección y las reglas, RF-017-07), la transición lineal de la cara ``transition_m`` (m, ≥ 0) y, **solo en el zig-zag**, el radio de
giro ``turn_radius_m`` y la plataforma mínima de retorno ``min_platform_m`` (m, > 0; HIPÓTESIS, D-19). Sin valor por defecto.

**La rampa por guía** (spec 032, T02; RF-032-01; DIFF-018q; plan 032 §5.2) es el tercer tipo, ``guide``: no tiene sentido, inicio ni
transición (los da la guía); pide la guía (``guide``: la capa de líneas y su elemento), las cotas de arranque y tope (``levels``), el desvío
máximo ``deviation_m``, el margen ``margin_m``, el modo ``mode`` («ampliar» o «dentro») y la distancia del caballón ``hump_m``, y admite
rellanos (``landings``), apartaderos (``turnouts``), revueltas (``switchbacks``) y el acuerdo vertical ``kv_m``. Los de lista se guardan en
texto JSON canónico (:data:`~design.params.PITRAMP_FORMS`) y :func:`guide_values` los da leídos (:class:`GuideRampValues`).
:func:`check_guide_levels` cruza las cotas: la tope por encima de la de arranque (``des.pit_guide_levels_order``) y cada rellano y apartadero
situado por su cota entre las dos (``des.pit_ramp_value_form``); lo que necesita la geometría (la guía en la corta, el fondo) es de T03.

**La pendiente** cumple ``0 < g ≤ pd`` con *pd* la pendiente máxima de diseño del perfil de pista elegido (:func:`check_ramp_gradient`;
nada se relaja). Que la pendiente **media** pase de *pm* se confirma al calcular (``des.pit_ramp_mean_over``, T de la rampa), no aquí.
Los **derivados** (:func:`required_length_m`, :func:`derived`) no son parámetros: la longitud de eje que pide subir un banco, ``h / g``,
la transición y la sección del perfil de pista.

:func:`edit_pit_ramps` es la operación de proyecto :data:`EDIT_PIT_RAMPS` (``des.edit_pit_ramps``; no se repite sola), con la mecánica de
:func:`design.pit_rose.edit_pit_roses`: una transacción, todo mirado antes de escribir, el código inmutable, el proyecto o una versión.
Python puro (nivel 8).
"""

from __future__ import annotations

import json
import math
import numbers
import sqlite3
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from ..core.constraints.model import constraint_code
from ..core.datasets.model import DatasetSpec
from ..core.params import ParameterStore
from ..core.provenance.contract import OperationDef
from ..core.provenance.operations import OperationProject, begin_operation
from .messages import DesignError
from .params import (
    PIT_GUIDE_FLOOR,
    PIT_RAMP_GUIDE,
    PITRAMP_FORMS,
    PITRAMP_GUIDE_ONLY,
    PITRAMP_GUIDE_REQUIRED,
    PitRampParam,
    RoadProfileParam,
    check_pitramp_value,
    pitramp_key,
    pitramp_structure,
    road_profile_key,
)
from .pit_rose import (
    Declaration,
    StoredEntry,
    coded_check_names,
    coded_create_table,
    coded_dataset_spec,
    coded_read,
    coded_rename,
    coded_write_value,
)
from .provenance import EDIT_PIT_RAMPS, PIT_PROJECT_OPERATIONS, PIT_RAMP_COMMAND
from .road_profiles import RoadDerived
from .road_profiles import read_profiles as read_road_profiles

__all__ = [
    "CODE_PREFIX",
    "EDIT_COMMAND",
    "EDIT_PIT_RAMPS",
    "OPERATIONS",
    "RAMPS_ROLE",
    "TABLE",
    "EditedRamps",
    "FinalLanding",
    "GuideLevels",
    "GuideRampValues",
    "GuideRef",
    "Landing",
    "PitRampDef",
    "RampDerived",
    "RampEdit",
    "Switchbacks",
    "Turnout",
    "check_guide_levels",
    "check_ramp",
    "check_ramp_gradient",
    "create_table",
    "dataset_spec",
    "derived",
    "edit_pit_ramps",
    "guide_values",
    "ramp_code",
    "ramp_names",
    "read_ramps",
    "required_length_m",
]

TABLE = "des_pit_ramp"
"""La tabla del proyecto de las definiciones de rampa (plan 018 §5.1): una fila por rampa, sin valores."""
EDIT_COMMAND = PIT_RAMP_COMMAND
"""La orden del catálogo que lanza la operación (la provisional de las rampas hasta que haya la propia: D-20)."""
RAMPS_ROLE = "pit_ramps_def"
"""El papel de :data:`TABLE` como salida de la operación."""
OPERATIONS: tuple[OperationDef, ...] = tuple(item for item in PIT_PROJECT_OPERATIONS if item.op_type == EDIT_PIT_RAMPS)
"""La operación de este módulo (``des.edit_pit_ramps``), de proyecto y sin repetición: la declara ``provenance`` (T03)."""
CODE_PREFIX = "ramp"
"""Lo que lleva delante un código cuyo nombre no empieza por una letra (``8%`` → ``ramp_8``)."""

_IDENTIFIER = "Definiciones de rampa"
_ZIGZAG = ("turn_radius_m", "min_platform_m")
"""Los dos valores que solo pide el zig-zag."""
_SPIRAL_AND_ZIGZAG = ("sense", "start", "transition_m")
"""Los que piden la espiral y el zig-zag y no la rampa por guía (su sentido, su inicio y su transición los da la guía)."""
_TEXT = (PitRampParam.TYPE, PitRampParam.SENSE, PitRampParam.START, PitRampParam.ROAD_PROFILE)


# --- La definición como dato -----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PitRampDef:
    """Una definición de rampa ya comprobada (RF-018-15): ``code`` inmutable, ``name`` libre y único, ``type``, ``sense``, ``start``,
    ``gradient_pct`` (%), ``road_profile`` (código del perfil de pista), ``transition_m`` (m) y, del zig-zag (``None`` en la
    espiral si no se dan), ``turn_radius_m`` y ``min_platform_m`` (m). De la rampa por guía (RF-032-01; ``None`` si no los tiene: la
    espiral y el zig-zag no los piden, y la rampa por guía no tiene ``sense``, ``start`` ni ``transition_m`` si no se dan): ``guide`` y
    ``levels`` (texto JSON canónico), ``deviation_m``, ``margin_m`` (m), ``mode``, ``landings``, ``turnouts`` y ``switchbacks`` (texto JSON
    canónico), ``hump_m`` y ``kv_m`` (m); leídos, con :func:`guide_values`."""

    code: str
    name: str
    type: str
    sense: str | None
    start: str | None
    gradient_pct: float
    road_profile: str
    transition_m: float | None
    turn_radius_m: float | None = None
    min_platform_m: float | None = None
    guide: str | None = None
    levels: str | None = None
    deviation_m: float | None = None
    margin_m: float | None = None
    mode: str | None = None
    landings: str | None = None
    turnouts: str | None = None
    switchbacks: str | None = None
    hump_m: float | None = None
    kv_m: float | None = None


@dataclass(frozen=True, slots=True)
class RampDerived:
    """Lo derivado de una definición (RF-018-15): la longitud de eje que pide un banco, ``length_per_bench_m`` = ``h / g`` (m), la
    ``transition_m`` (m) y, si se da el perfil de pista, su ``section_m`` (m; si no, ``None``)."""

    length_per_bench_m: float
    transition_m: float | None
    section_m: float | None


def check_ramp_gradient(name: str, code: str, gradient_pct: float, max_gradient_pct: float, road_profile_name: str) -> None:
    """``g ≤ pd`` (RF-018-15): ``DesignError`` ``des.pit_ramp_gradient_over`` nombrando la rampa ``name``, el perfil de pista, la clave
    ``des.pitramp.{code}.gradient_pct``, *g* y *pd*, si la pendiente de diseño pasa de la máxima del perfil; la igualdad vale.
    :class:`ValueError` si ``max_gradient_pct`` no es un número > 0 y finito (un error del programa)."""
    limit = _real(max_gradient_pct, "la pendiente máxima de diseño")
    if limit <= 0.0:
        raise ValueError(f"la pendiente máxima de diseño {max_gradient_pct!r} no es > 0")
    if gradient_pct > limit:
        raise DesignError("des.pit_ramp_gradient_over", obj=f"Rampa «{name}»", field=pitramp_key(code, PitRampParam.GRADIENT),
                          value=gradient_pct, profile=name, limit=limit, other=road_profile_name)


def check_ramp(name: str, code: str, values: Mapping[str, object], *, max_gradient_pct: float, road_profile_name: str) -> PitRampDef:
    """La definición de rampa ``name`` de código ``code`` con ``values`` (por último segmento de la clave: ``type``, ``sense``,
    ``start``, ``gradient_pct``, ``road_profile``, ``transition_m``, ``turn_radius_m``, ``min_platform_m``), ya comprobada y completa:
    cada valor con :func:`~design.params.check_pitramp_value` (``des.pit_ramp_value_missing`` o ``_range`` nombrando la rampa, la clave
    y el valor; ``0 < g ≤ 100``, transición ≥ 0, radio y plataforma > 0, el radio y la plataforma **obligatorios solo en el zig-zag**)
    y después ``g ≤ pd`` (:func:`check_ramp_gradient`, con ``max_gradient_pct`` el *pd* del perfil de pista ``road_profile_name``).
    :class:`ValueError` si ``values`` trae un nombre que no es de una rampa o ``max_gradient_pct`` no vale, :class:`TypeError` si un
    valor no es del tipo (errores del programa; RF-018-15).

    **La rampa por guía** (``type`` ``guide``; RF-032-01, DIFF-018q) no pide el sentido, el inicio ni la transición, y pide la guía, las
    cotas, el desvío, el margen, el modo y el caballón (:data:`~design.params.PITRAMP_GUIDE_REQUIRED`); los rellanos, los apartaderos, las
    revueltas y Kv, si se dan (``des.pit_ramp_value_form`` si no tienen su forma). Después, sus cotas (:func:`check_guide_levels`). La
    espiral y el zig-zag no piden los de la guía; si se dan, se comprueban igual."""
    unknown = [key for key in values if key not in {param.value for param in PitRampParam}]
    if unknown:
        raise ValueError(f"{', '.join(unknown)} no son valores de una definición de rampa")
    found: dict[str, Any] = {}
    kind = check_pitramp_value(name, code, PitRampParam.TYPE, values.get(PitRampParam.TYPE.value))
    found["type"] = kind
    for param in PitRampParam:
        if param is PitRampParam.TYPE:
            continue
        found[param.value] = check_pitramp_value(name, code, param, values.get(param.value), required=_required(param, str(kind)))
    _real(max_gradient_pct, "la pendiente máxima de diseño")
    check_ramp_gradient(name, code, found["gradient_pct"], max_gradient_pct, road_profile_name)
    check_guide_levels(name, code, found)
    return PitRampDef(code, name, **{param.value: found[param.value] for param in PitRampParam})


def _required(param: PitRampParam, kind: str) -> bool:
    """Si la rampa de tipo ``kind`` pide ``param`` (RF-018-15, RF-032-01)."""
    if param in PITRAMP_GUIDE_ONLY:
        return kind == PIT_RAMP_GUIDE and param in PITRAMP_GUIDE_REQUIRED
    if param.value in _ZIGZAG:
        return kind == "zigzag"
    if param.value in _SPIRAL_AND_ZIGZAG:
        return kind != PIT_RAMP_GUIDE
    return True


def check_guide_levels(name: str, code: str, values: Mapping[str, object]) -> None:
    """Las cotas de la rampa por guía ``name`` (de código ``code``) con ``values`` (por último segmento de la clave, **ya comprobados**: los
    de lista en su texto canónico; los que faltan, ``None`` o ausentes), sin geometría (RF-032-03, RF-032-06, RF-032-14): con una cota de
    arranque dada (no el fondo), la tope por encima (``des.pit_guide_levels_order`` con las dos); cada rellano intermedio situado por su
    cota, entre la de arranque y la tope sin llegar a ellas, y cada apartadero, entre las dos (``des.pit_ramp_value_form`` en ``landings`` o
    ``turnouts``, con las cotas). Sin cotas no hace nada; con el fondo, solo mira la tope (la de abajo la mira T03, con la corta)."""
    levels = values.get(PitRampParam.LEVELS.value)
    if not isinstance(levels, str) or not levels:
        return
    found: Any = pitramp_structure(PitRampParam.LEVELS, levels)
    start, top = found["start"], float(found["top"])
    given = start != PIT_GUIDE_FLOOR
    if given and top <= float(start):
        raise DesignError("des.pit_guide_levels_order", obj=f"Rampa «{name}»", field=pitramp_key(code, PitRampParam.LEVELS), value=top,
                          profile=name, start=float(start))
    span = f"{float(start):g} y {top:g} m" if given else f"el fondo y {top:g} m"

    def inside(level: float, strict: bool) -> bool:
        if strict:
            return level < top and (not given or level > float(start))
        return level <= top and (not given or level >= float(start))

    for param, what, strict in ((PitRampParam.LANDINGS, "el rellano", True), (PitRampParam.TURNOUTS, "el apartadero", False)):
        text = values.get(param.value)
        if not isinstance(text, str) or not text:
            continue
        stored: Any = pitramp_structure(param, text)
        items = stored["intermediate"] if param is PitRampParam.LANDINGS else stored
        for number, item in enumerate(items, start=1):
            level = item.get("level")
            if level is not None and not inside(float(level), strict):
                raise DesignError("des.pit_ramp_value_form", obj=f"Rampa «{name}»", field=pitramp_key(code, param), value=text,
                                  profile=name, form=PITRAMP_FORMS[param.value],
                                  reason=f"{what} {number}, a la cota {float(level):g} m, no queda entre la de arranque y la tope ({span})")


# --- Los valores de la rampa por guía, leídos ------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class GuideRef:
    """La guía de una rampa (RF-032-01, D-9): la capa de líneas del proyecto (``layer``) y su elemento (``feature``: su ``fid`` o su
    nombre, como en la 017)."""

    layer: str
    feature: str


@dataclass(frozen=True, slots=True)
class GuideLevels:
    """La cota de arranque (``start``, m; ``None`` = el fondo de la corta, que resuelve la geometría) y la tope (``top``, m)."""

    start: float | None
    top: float

    @property
    def from_floor(self) -> bool:
        """Si la rampa arranca del fondo."""
        return self.start is None


@dataclass(frozen=True, slots=True)
class Landing:
    """Un rellano intermedio (RF-032-06): su longitud de eje (``length_m``) y su lugar, a una cota (``level``, m) **o** a una abscisa del
    eje (``station``, m)."""

    length_m: float
    level: float | None = None
    station: float | None = None


@dataclass(frozen=True, slots=True)
class FinalLanding:
    """El rellano final, a la cota tope (RF-032-06): su largo y su ancho (m)."""

    length_m: float
    width_m: float


@dataclass(frozen=True, slots=True)
class Turnout:
    """Un apartadero (RF-032-14): su largo y su ancho (m) y su lugar, a una cota (``level``) **o** a una abscisa (``station``), m."""

    length_m: float
    width_m: float
    level: float | None = None
    station: float | None = None


@dataclass(frozen=True, slots=True)
class Switchbacks:
    """Las revueltas en rellano (RF-032-13, D-5, H-5): los ``vertices`` de la guía donde vuelve (numerados desde 1, en orden), el radio
    interior ``inner_radius_m``, el sobreancho ``widening_m`` (m) y la pendiente en la revuelta ``gradient_pct`` (%; 0 = rellano)."""

    vertices: tuple[int, ...]
    inner_radius_m: float
    widening_m: float
    gradient_pct: float


@dataclass(frozen=True, slots=True)
class GuideRampValues:
    """Los valores de una rampa por guía, leídos (RF-032-01): la guía, las cotas, el desvío máximo, el margen (m), el modo (``widen`` o
    ``inside``), la distancia del caballón (m), Kv (m; ``None`` sin acuerdos), los rellanos intermedios, el rellano final (``None`` si no
    tiene), los apartaderos y las revueltas (``None`` si no tiene)."""

    guide: GuideRef
    levels: GuideLevels
    deviation_m: float
    margin_m: float
    mode: str
    hump_m: float
    kv_m: float | None
    landings: tuple[Landing, ...]
    final_landing: FinalLanding | None
    turnouts: tuple[Turnout, ...]
    switchbacks: Switchbacks | None


def guide_values(ramp: PitRampDef) -> GuideRampValues:
    """Los valores de la rampa por guía ``ramp`` (ya comprobada con :func:`check_ramp`), leídos de sus textos canónicos.
    :class:`ValueError` si ``ramp`` no es una rampa por guía (un error del programa)."""
    if ramp.type != PIT_RAMP_GUIDE or ramp.guide is None or ramp.levels is None:
        raise ValueError(f"la rampa {ramp.code!r} es de tipo {ramp.type!r}, no una rampa por guía completa")
    ref: Any = pitramp_structure(PitRampParam.GUIDE, ramp.guide)
    levels: Any = pitramp_structure(PitRampParam.LEVELS, ramp.levels)
    landings: Any = ({"intermediate": [], "final": None} if ramp.landings is None
                     else pitramp_structure(PitRampParam.LANDINGS, ramp.landings))
    turnouts: Any = [] if ramp.turnouts is None else pitramp_structure(PitRampParam.TURNOUTS, ramp.turnouts)
    turns: Any = None if ramp.switchbacks is None else pitramp_structure(PitRampParam.SWITCHBACKS, ramp.switchbacks)
    final = landings["final"]
    return GuideRampValues(
        guide=GuideRef(ref["layer"], ref["feature"]),
        levels=GuideLevels(None if levels["start"] == PIT_GUIDE_FLOOR else float(levels["start"]), float(levels["top"])),
        deviation_m=float(ramp.deviation_m), margin_m=float(ramp.margin_m), mode=str(ramp.mode),  # type: ignore[arg-type]
        hump_m=float(ramp.hump_m), kv_m=ramp.kv_m,  # type: ignore[arg-type]
        landings=tuple(Landing(item["length"], level=item.get("level"), station=item.get("station")) for item in landings["intermediate"]),
        final_landing=None if final is None else FinalLanding(final["length"], final["width"]),
        turnouts=tuple(Turnout(item["length"], item["width"], level=item.get("level"), station=item.get("station")) for item in turnouts),
        switchbacks=None if turns is None else Switchbacks(tuple(turns["vertices"]), turns["inner_radius"], turns["widening"],
                                                           turns["gradient_pct"]))


def _real(value: object, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise TypeError(f"{what} es un número real, no {value!r}")
    found = float(value)
    if not math.isfinite(found):
        raise ValueError(f"{what} {value!r} no es finito")
    return found


def required_length_m(height_m: float, gradient_pct: float) -> float:
    """La longitud de eje (m) que pide subir o bajar un banco de ``height_m`` m con la pendiente ``gradient_pct`` %, ``h / g``
    (RF-018-15): 100 m con 9 m y el 9 %. :class:`ValueError` si alguno no es > 0 y finito; :class:`TypeError` si no es un número."""
    height = _real(height_m, "la altura")
    gradient = _real(gradient_pct, "la pendiente")
    if height <= 0.0:
        raise ValueError(f"la altura {height_m!r} no es > 0")
    if gradient <= 0.0:
        raise ValueError(f"la pendiente {gradient_pct!r} no es > 0")
    return height * 100.0 / gradient


def derived(ramp: PitRampDef, height_m: float, road: RoadDerived | None = None) -> RampDerived:
    """Los derivados de ``ramp`` para un banco de ``height_m`` m (RF-018-15); con los derivados del perfil de pista ``road``
    (:func:`design.road_profiles.derived`), también la sección."""
    return RampDerived(required_length_m(height_m, ramp.gradient_pct), ramp.transition_m, None if road is None else road.section_m)


# --- La tabla ----------------------------------------------------------------------------------------------------------------


def create_table(conn: sqlite3.Connection) -> bool:
    """Crea la tabla :data:`TABLE` en la transacción de ``conn`` si falta y dice si la creó. No confirma."""
    return coded_create_table(conn, TABLE, _IDENTIFIER)


def dataset_spec() -> DatasetSpec:
    """El dato del proyecto de :data:`TABLE` (tabla de atributos de ``des``, no editable en QGIS)."""
    return coded_dataset_spec(TABLE, RAMPS_ROLE)


def read_ramps(conn: sqlite3.Connection) -> tuple[StoredEntry, ...]:
    """Las definiciones de rampa del proyecto en el orden en que se crearon (ninguna si aún no hay tabla)."""
    return coded_read(conn, TABLE)


def ramp_names(conn: sqlite3.Connection) -> dict[str, str]:
    """Código → nombre de las rampas del proyecto (RF-018-04). Vacío si no hay tabla."""
    return {item.code: item.name for item in read_ramps(conn)}


def ramp_code(name: str, taken: Iterable[str]) -> str:
    """El código de una rampa nueva: su nombre en ASCII y en minúsculas, sin tildes y con «_» en lugar de lo demás
    (``RAMPA NORTE`` → ``rampa_norte``), con ``ramp_`` delante si no empieza por una letra (``ramp`` si no queda nada), de como mucho
    32 caracteres, y ``_2``, ``_3``… si ya está en ``taken``: el código de una rampa existente no se reutiliza ni cambia."""
    return constraint_code(name, set(taken), prefix=CODE_PREFIX)


# --- Lo que pide la persona ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RampEdit:
    """Una edición de una definición de rampa. Sin ``code``, una **nueva**: su ``name`` y sus ``values`` (los de
    :class:`~design.params.PitRampParam`; el radio y la plataforma solo en el zig-zag; sin valor por defecto); el código sale del
    nombre. Con ``code``, una que ya existe: ``name`` la renombra (sin tocar el código) y ``values`` completa lo que falta en el
    ámbito de la declaración (los que el ámbito ya tiene se rechazan: cambiarlos es de «Parámetros»). Otra clave es un error del
    programa (``ValueError``)."""

    name: str | None = None
    code: str = ""
    values: Mapping[PitRampParam | str, object] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "values", MappingProxyType({PitRampParam(key): value for key, value in dict(self.values or {}).items()}))


@dataclass(frozen=True, slots=True)
class EditedRamps:
    """Lo que dejó :func:`edit_pit_ramps`: su ``operation_uid``, todas las ``ramps`` del proyecto después, y los códigos de las rampas
    ``created``, ``renamed`` y ``completed``."""

    operation_uid: str
    ramps: tuple[StoredEntry, ...]
    created: tuple[str, ...]
    renamed: tuple[str, ...]
    completed: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Plan:
    created: tuple[tuple[str, str, Mapping[PitRampParam, float | str]], ...]
    renamed: tuple[tuple[str, str], ...]
    completed: tuple[tuple[str, Mapping[PitRampParam, float | str]], ...]

    def settings(self, declaration: Declaration | None) -> dict[str, Any]:
        return {
            "created": [[code, name] for code, name, _values in self.created],
            "renamed": [[code, name] for code, name in self.renamed],
            "completed": [[code, [param.value for param in values]] for code, values in self.completed],
            "version": None if declaration is None else declaration.version,
        }


def _text(value: object, what: str) -> str | None:
    if value is not None and not isinstance(value, str):
        raise TypeError(f"{what} es un texto, no {value!r}")
    return value


def _effective(conn: sqlite3.Connection, store: ParameterStore, keys: Mapping[str, str], version: str | None) -> dict[str, Any]:
    """Los valores con valor de ``keys`` (último segmento → clave) en el ámbito: los de la versión y, si no, los del proyecto."""
    chain = ("version", "project") if version is not None else ("project",)
    found = store.resolve_many(conn, keys.values(), chain, version=version)
    return {last: json.loads(found[key].value_json) for last, key in keys.items() if key in found and found[key].value_json is not None}


def _max_gradient(conn: sqlite3.Connection, store: ParameterStore, name: str, road: str, version: str | None) -> tuple[float, str]:
    """La pendiente máxima de diseño *pd* (%) y el nombre del perfil de pista ``road`` (su código) en el ámbito: ``DesignError``
    ``des.pit_ramp_value_range`` si el perfil no existe en el proyecto y ``des.road_profile_value_missing`` si no tiene *pd*."""
    stored = {item.code: item.name for item in read_road_profiles(conn)}
    if road not in stored:
        listed = ", ".join(f"«{code}»" for code in stored) or "ninguno"
        raise DesignError("des.pit_ramp_value_range", obj=f"Rampa «{name}»", field="road_profile", value=road, profile=name,
                          range=f"un perfil de pista del proyecto ({listed})")
    key = road_profile_key(road, RoadProfileParam.MAX_GRADIENT)
    found = _effective(conn, store, {"max_gradient_pct": key}, version)
    if "max_gradient_pct" not in found:
        raise DesignError("des.road_profile_value_missing", obj=f"Perfil de pista «{stored[road]}»", field=key, value=None,
                          profile=stored[road])
    return float(found["max_gradient_pct"]), stored[road]


def _plan(conn: sqlite3.Connection, store: ParameterStore, stored: Sequence[StoredEntry], edits: Sequence[RampEdit],
          declaration: Declaration | None) -> _Plan:
    """Comprueba ``edits`` sobre las rampas ``stored`` sin escribir nada y devuelve lo que se escribirá: ``DesignError`` (sin nombre,
    nombre repetido, valor sin valor o fuera de rango, ``g > pd``); ``ValueError`` si la rampa no existe, sale dos veces, la edición
    no cambia nada o hay valores sin declaración; ``TypeError`` si un nombre o un valor no es del tipo."""
    version = None if declaration is None else declaration.version
    by_code = {item.code: item for item in stored}
    taken = set(by_code)
    names = {item.code: item.name for item in stored}
    fresh = sum(1 for edit in edits if not edit.code)
    created: list[tuple[str, str, Mapping[PitRampParam, float | str]]] = []
    renamed: list[tuple[str, str]] = []
    completed: list[tuple[str, Mapping[PitRampParam, float | str]]] = []
    seen: set[str] = set()
    position = 0
    for edit in edits:
        values = edit.values or {}
        if values and declaration is None:
            raise ValueError("escribir los valores de una rampa necesita su declaración: origen, decisor y motivo (Declaration)")
        raw = _text(edit.name, "el nombre de una rampa")
        if not edit.code:
            position += 1
            name = (raw or "").strip()
            if not name:
                shown = "nueva" if fresh == 1 else f"nueva {position}"
                raise DesignError("des.pit_ramp_name_missing", obj=f"Rampa «{shown}»", field="name", value=raw, profile=shown)
            code = ramp_code(name, taken)
            taken.add(code)
            names[code] = name
            plain = {param.value: value for param, value in values.items()}
            road = plain.get("road_profile")
            if isinstance(road, str) and road.strip():
                limit, road_name = _max_gradient(conn, store, name, road.strip(), version)
            else:  # check_ramp lo rechaza por falta de valor (o de tipo) antes de usar el límite
                limit, road_name = 1.0, ""
            ramp = check_ramp(name, code, plain, max_gradient_pct=limit, road_profile_name=road_name)
            created.append((code, name, MappingProxyType({param: getattr(ramp, param.value) for param in PitRampParam
                                                          if getattr(ramp, param.value) is not None})))
            continue
        row = by_code.get(edit.code)
        if row is None:
            raise ValueError(f"la rampa {edit.code!r} no existe en el proyecto")
        if edit.code in seen:
            raise ValueError(f"la rampa {edit.code!r} sale dos veces en la misma edición")
        seen.add(edit.code)
        name = row.name if raw is None else raw.strip()
        if not name:
            raise DesignError("des.pit_ramp_name_missing", obj=f"Rampa «{edit.code}»", field="name", value=raw, profile=edit.code)
        checked = {param: check_pitramp_value(name, edit.code, param, value, required=True) for param, value in values.items()}
        if name == row.name and not checked:
            raise ValueError(f"la edición de la rampa {edit.code!r} no cambia nada")
        if name != row.name:
            names[edit.code] = name
            renamed.append((edit.code, name))
        if checked:
            keys = {param.value: pitramp_key(edit.code, param) for param in PitRampParam}
            merged = {**_effective(conn, store, keys, version), **{param.value: value for param, value in checked.items()}}
            if "gradient_pct" in merged and merged.get("road_profile"):  # con los valores efectivos del ámbito (RF-018-15)
                limit, road_name = _max_gradient(conn, store, name, str(merged["road_profile"]), version)
                check_ramp_gradient(name, edit.code, float(merged["gradient_pct"]), limit, road_name)
            check_guide_levels(name, edit.code, merged)  # las cotas de la rampa por guía (RF-032-03, 06 y 14)
            completed.append((edit.code, MappingProxyType(checked)))
    coded_check_names(names.items(), "des.pit_ramp_name_repeated", "definiciones de rampa")
    return _Plan(tuple(created), tuple(renamed), tuple(completed))


def _write_values(conn: sqlite3.Connection, store: ParameterStore, code: str, values: Mapping[PitRampParam, float | str],
                  declared: Declaration) -> None:
    for param in PitRampParam:
        if param in values:
            coded_write_value(conn, store, pitramp_key(code, param), values[param], declared)


def edit_pit_ramps(project: OperationProject, edits: Iterable[RampEdit], declaration: Declaration | None = None) -> EditedRamps:
    """Registra ``des.edit_pit_ramps``: aplica ``edits`` (:class:`RampEdit`) en **una** transacción y devuelve lo que dejó. Cada rampa
    nueva recibe su código del nombre y sus valores, y cada una que se completa los que da; ``declaration`` dice con qué origen,
    decisor, motivo y tipo se escriben (obligatoria si hay valores) y en qué ámbito (el proyecto o una versión).

    Se mira todo antes de registrar nada: ``DesignError`` ``des.pit_ramp_name_missing``, ``_name_repeated``, ``_value_missing``,
    ``_value_range`` o ``_gradient_over`` nombrando la rampa, el campo y el valor (RF-018-15), con la pendiente máxima de diseño del
    perfil de pista **del ámbito**; ``ValueError`` o ``TypeError`` si la edición es un error del programa. Lo que falla después
    (``ParamError`` por un valor que ya existe o un origen sin decir…) lo deshace todo y deja la operación fallida."""
    edits = tuple(edits)
    if not edits:
        raise ValueError("una edición de las definiciones de rampa cambia al menos una")
    store = ParameterStore(project)  # type: ignore[arg-type]
    with project.read() as conn:
        stored = read_ramps(conn)
        plan = _plan(conn, store, stored, edits, declaration)
    handle = begin_operation(project, EDIT_PIT_RAMPS, settings=plan.settings(declaration), executor="blender")
    try:
        with project.write_transaction() as conn:
            made = create_table(conn)
            for code, name, _values in plan.created:
                conn.execute(f"INSERT INTO {TABLE} (uid, code, name, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
                             (uuid.uuid4().hex, code, name, project.session.user_host, handle.started_at))
            if plan.renamed:
                coded_rename(conn, TABLE, plan.renamed)
            if declaration is not None:
                for code, _name, values in plan.created:
                    _write_values(conn, store, code, values, declaration)
                for code, values in plan.completed:
                    _write_values(conn, store, code, values, declaration)
            handle.complete(
                conn, outputs=(dataset_spec(),) if made or plan.created or plan.renamed else (),
                message=(f"Definiciones de rampa: {len(plan.created)} creadas, {len(plan.renamed)} renombradas, "
                         f"{len(plan.completed)} completadas"))
    except Exception as error:
        handle.fail(str(error) or type(error).__name__)
        raise
    with project.read() as conn:
        after = read_ramps(conn)
    return EditedRamps(handle.uid, after, tuple(code for code, _name, _values in plan.created), tuple(code for code, _name in plan.renamed),
                       tuple(code for code, _values in plan.completed))
