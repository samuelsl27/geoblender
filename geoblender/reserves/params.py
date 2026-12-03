# SPDX-License-Identifier: GPL-3.0-or-later
"""Parámetros de la cubicación (spec 011; RF-011-04, RF-011-09, RF-011-14, RF-011-19,
RF-011-21; plan 011 §5.2.2; ADR-0013; RF-008-01 a RF-008-06).

Cada valor que cambia una cifra de ``res`` y no es un dato es un parámetro con **clave, tipo
de valor, unidad, rango, valor por defecto, tipo y procedencia**, declarado con el
:class:`ParamDef` de ``core.params`` (spec 008), como ``gis.params``. Los tres del proyecto
son ADOPTADO de origen ``algorithm``, decididos por Samuel (IMGA) en las dudas de la spec, y
quedan «sin confirmar» en el proyecto hasta que una persona los confirma; los tres son **del
proyecto** (RF-011-21: el espesor mínimo y el umbral de presencia no cambian por versión):

- ``res.min_thickness_m`` (:data:`MIN_THICKNESS`; RF-011-04, D-6): el espesor mínimo, un
  **umbral** (la celda cuya diferencia no pasa de él no cuenta; la que pasa, cuenta entera),
  0 m en [0; 10] m: el volumen exacto.
- ``res.anthropic_presence_m`` (:data:`ANTHROPIC_PRESENCE`; RF-011-14, D-7): el umbral único
  de presencia de las unidades antrópicas (presente donde su espesor pasa de él), 0,30 m en
  [0; 10] m.
- ``res.stages_tolerance_pct`` (:data:`STAGES_TOLERANCE`; RF-011-19, D-14 e): la diferencia
  entre la suma de los momentos de extracción y la cubicación directa por encima de la cual
  se avisa, 1 % en (0; 100] %.

La altura de banco (``res.bench_height_m``, :data:`BENCH_HEIGHT`) **no** es un parámetro del
proyecto: las rodajas, el anclaje y la cota constante son ajustes de cada cubicación
(``gb_operation.settings``). Su :data:`BENCH_HEIGHT_DEF`, sin registrar y sin valor por
defecto, solo comprueba el rango, (0; 100] m (RF-008-03; plan §5.2.2 y A4).

La densidad in situ, el K y los porcentajes son **familias** de parámetros (:data:`FAMILIES`;
ADR-0027, D-17): una clave por unidad y por componente de la columna de materiales, con su
código inmutable (D-18), **sin valor por defecto** (D-8: una densidad supuesta acabaría en un
informe) y HIPÓTESIS hasta que una persona los declara (MEDIDO del ensayo, ADOPTADO o
HIPÓTESIS). La densidad es del proyecto; el K y los porcentajes, de versión (D-11, RF-011-21).

- ``res.unit.{u}.density`` y ``res.unit.{u}.{c}.density``: t/m³ en (0; 10] (una unidad que no
  es compuesta y cada componente; :func:`density_key`).
- ``res.unit.{u}.swell`` y ``res.unit.{u}.{c}.swell``: K (—) en [1; 3] (:func:`swell_key`).
- ``res.unit.{u}.{c}.percent``: el porcentaje de un componente en su unidad compuesta, % en
  [0; 100] (:func:`percent_key`; que sumen 100 lo comprueban las toneladas, RF-011-15).

**Las de la spec 022** (T03; plan 022 §5.2.2; ADR-0027; D-4 a D-7 y D-19), **aparte** de las anteriores como ``design.params`` con
``QUARRY_*`` (``bl`` las registra junto a ellas): el umbral de informe de la partición (:data:`REPORT_TOLERANCE`,
``res.phases.report_tol_m2``, del proyecto, 0,01 m² ADOPTADO «sin confirmar»; :data:`PLAN_DEFINITIONS`, :data:`PLAN_PARAMS`) y
26 **familias de versión por elemento** (:data:`PLAN_FAMILIES`): ``res.phases.{c}.…`` (las reglas de la partición ``{c}``),
``res.plan.{p}.…`` (el plan ``{p}``), ``res.plan.{p}.per.{i}.…`` (el periodo ``{i}``), ``res.plan.{p}.front.{f}.…`` (el frente
``{f}``) y ``res.plan.{p}.share.{f}.{i}`` (el reparto del frente en el periodo), con el código inmutable de cada elemento (D-18) y
las claves de :func:`phase_key`, :func:`plan_key`, :func:`period_key`, :func:`front_key` y :func:`share_key`. **Sin valor por
defecto** (D-6, D-7: HIPÓTESIS hasta que una persona los declara) salvo la magnitud ``t`` (D-4), el 0,5 % de tolerancia (D-5) y
los 365,25 días del año (D-19), ADOPTADO «sin confirmar»; el paso de la malla (``step_m``) tampoco lo tiene: sin valor es el de la
rejilla del proyecto y lo resuelve el dominio (T05). **La producción y el objetivo de un periodo van en claves separadas por magnitud**
(``production_t`` en t/año y ``production_m3`` en m³/año; ``target_t`` en t y ``target_m3`` en m³: un parámetro tiene una unidad fija, y el
catálogo de unidades no tiene una variable); la magnitud del plan (``magnitude``, ``t`` o ``m3``) elige cuál se lee y la otra ha de estar
vacía (el dominio rechaza lo que contradice: ``reserves.plan_model``).
:func:`check_value` comprueba un valor con su rango, también el 90° y el 360° **excluidos** que ``ParamDef`` no sabe excluir.

- :data:`DEFINITIONS`, las del plan §5.2.2 en su orden, cada una con su etiqueta
  (``label_msgid``, con su español en ``core/i18n/messages.toml``) para el panel de parámetros
  (RF-008-06); :data:`PARAMS`, por clave (:func:`index_definitions`).
- :func:`param` y :func:`default`: la definición y el valor por defecto de una clave (también
  de la altura de banco).

``bl`` registra :data:`DEFINITIONS` y :data:`FAMILIES` en ``core.params``
(``register_definitions``, ``register_families``) y las quita con
``unregister_definitions("res")`` y ``unregister_families("res")``. Python puro (nivel 9:
``core`` y ``gis``); importarlo no registra nada.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from ..core.params import ParamDef, ParamError, ParamFamily, ParamValue
from ..gis.params import index_definitions

__all__ = [
    "ANTHROPIC_PRESENCE",
    "BENCH_HEIGHT",
    "BALANCE_FAMILIES",
    "BENCH_HEIGHT_DEF",
    "DEFINITIONS",
    "FAMILIES",
    "FRONT_MODES",
    "MAGNITUDES",
    "MIN_THICKNESS",
    "PARAMS",
    "PERIOD_MODES",
    "PLAN_DEFINITIONS",
    "PLAN_FAMILIES",
    "PLAN_PARAMS",
    "REPORT_TOLERANCE",
    "STAGES_TOLERANCE",
    "FrontParam",
    "ParamDef",
    "ParamValue",
    "PeriodParam",
    "PhaseParam",
    "PlanParam",
    "BalanceParam",
    "balance_key",
    "check_balance_value",
    "check_value",
    "default",
    "density_key",
    "front_key",
    "index_definitions",
    "param",
    "percent_key",
    "period_key",
    "phase_key",
    "plan_key",
    "ramps_key",
    "share_key",
    "swell_key",
]

MIN_THICKNESS = "res.min_thickness_m"
"""Espesor mínimo (m): umbral del desmonte y del terraplén (RF-011-04)."""
ANTHROPIC_PRESENCE = "res.anthropic_presence_m"
"""Umbral único de presencia de las unidades antrópicas (m; RF-011-14)."""
STAGES_TOLERANCE = "res.stages_tolerance_pct"
"""Tolerancia de los momentos de extracción frente a la directa (%; RF-011-19)."""
BENCH_HEIGHT = "res.bench_height_m"
"""Altura de banco (m) de una cubicación por rodajas: un ajuste, no un parámetro (RF-011-09)."""

_D6 = "Spec 011, D-6: umbral, no resta; 0 m da el volumen exacto (Samuel, IMGA, 23/10/2026)"
_D7 = "Spec 011, D-7: 0,30 m (Samuel, IMGA, 23/10/2026)"
_D14 = "Spec 011, D-14 (e): aviso por encima del 1 % (Samuel, IMGA, 23/10/2026)"
_A4 = "Plan 011 §5.2.2 y A4: altura de banco en (0; 100] m, sin valor por defecto"

DEFINITIONS: tuple[ParamDef, ...] = (
    ParamDef(MIN_THICKNESS, "float", "m", 0.0, 0.0, 10.0, ("RF-011-04",), _D6,
             label_msgid="Minimum thickness of cut and fill"),
    ParamDef(ANTHROPIC_PRESENCE, "float", "m", 0.30, 0.0, 10.0, ("RF-011-14",), _D7,
             label_msgid="Presence threshold of anthropic units"),
    ParamDef(STAGES_TOLERANCE, "float", "%", 1.0, 0.0, 100.0, ("RF-011-19",), _D14,
             min_exclusive=True, label_msgid="Tolerance of the extraction stages"),
)
"""Los parámetros del proyecto de la tabla del plan 011 §5.2.2, en su orden."""

BENCH_HEIGHT_DEF = ParamDef(BENCH_HEIGHT, "float", "m", None, 0.0, 100.0, ("RF-011-09",), _A4,
                            min_exclusive=True, allow_empty=True, label_msgid="Bench height")
"""La altura de banco: comprueba el ajuste de una cubicación; **no se registra**."""

PARAMS: Mapping[str, ParamDef] = index_definitions(DEFINITIONS)
"""Las definiciones del proyecto por clave (solo lectura)."""

_D8 = ("Spec 011, D-8: sin valor por defecto; lo declara una persona con su tipo (MEDIDO del "
       "ensayo, ADOPTADO o HIPÓTESIS) (Samuel, IMGA, 23/10/2026)")
_DENSITY_LABEL = "In-situ density"
_SWELL_LABEL = "Swell factor"
_PERCENT_LABEL = "Share of the component"
_UNIT_RFS = ("RF-011-11", "RF-011-16", "RF-011-17")
_COMPONENT_RFS = ("RF-011-15", "RF-011-16", "RF-011-17")
_VERSION_RF = ("RF-011-21",)


def _family(pattern: str, unit: str, minimum: float, maximum: float, rfs: tuple[str, ...],
            label: str, *, scope: str, min_exclusive: bool = False) -> ParamFamily:
    """Una familia sin valor por defecto (D-8), HIPÓTESIS, cuya plantilla tiene la clave del
    patrón con cada variable por su nombre (``res.unit.u.density``)."""
    template = ParamDef(pattern.replace("{", "").replace("}", ""), "float", unit, None, minimum,
                        maximum, rfs, _D8, min_exclusive=min_exclusive, allow_empty=True,
                        kind="HIPÓTESIS", source_kind="person", scope=scope,
                        label_msgid=label)
    return ParamFamily(pattern, template)


FAMILIES: tuple[ParamFamily, ...] = (
    _family("res.unit.{u}.density", "t/m3", 0.0, 10.0, _UNIT_RFS, _DENSITY_LABEL,
            scope="project", min_exclusive=True),
    _family("res.unit.{u}.swell", "-", 1.0, 3.0, _UNIT_RFS + _VERSION_RF, _SWELL_LABEL,
            scope="version"),
    _family("res.unit.{u}.{c}.density", "t/m3", 0.0, 10.0, _COMPONENT_RFS, _DENSITY_LABEL,
            scope="project", min_exclusive=True),
    _family("res.unit.{u}.{c}.swell", "-", 1.0, 3.0, _COMPONENT_RFS + _VERSION_RF, _SWELL_LABEL,
            scope="version"),
    _family("res.unit.{u}.{c}.percent", "%", 0.0, 100.0, ("RF-011-15", *_VERSION_RF),
            _PERCENT_LABEL, scope="version"),
)
"""Las familias de la columna de materiales (plan §5.2.2; ADR-0027), sin valor por defecto."""

_CODE = re.compile(r"[a-z][a-z0-9_]*")


def _element(unit: str, component: str | None) -> str:
    """``res.unit.<unidad>[.<componente>]``; :class:`ValueError` si un código no vale."""
    codes = (unit,) if component is None else (unit, component)
    for code in codes:
        if not isinstance(code, str) or _CODE.fullmatch(code) is None:
            raise ValueError(f"el código {code!r} no es [a-z][a-z0-9_]* (D-18)")
    return "res.unit." + ".".join(codes)


def density_key(unit: str, component: str | None = None) -> str:
    """La clave de la densidad in situ de la unidad ``unit`` o de su componente
    ``component`` (por sus códigos): ``res.unit.capa_util.caliza.density``."""
    return _element(unit, component) + ".density"


def swell_key(unit: str, component: str | None = None) -> str:
    """La clave del K de la unidad ``unit`` o de su componente ``component``."""
    return _element(unit, component) + ".swell"


def percent_key(unit: str, component: str) -> str:
    """La clave del porcentaje del componente ``component`` en su unidad compuesta ``unit``."""
    return _element(unit, component) + ".percent"

_ALL: Mapping[str, ParamDef] = index_definitions((*DEFINITIONS, BENCH_HEIGHT_DEF))


def param(key: str) -> ParamDef:
    """La definición de ``key`` (una de :data:`PARAMS` o la altura de banco);
    :class:`KeyError` si no es un parámetro de la cubicación (un error del programa)."""
    found = _ALL.get(key) or PLAN_PARAMS.get(key)  # el umbral de las fases (spec 022) es de PLAN_PARAMS
    if found is None:
        raise KeyError(f"«{key}» no es un parámetro de la cubicación (reserves/params.py)")
    return found


def default(key: str) -> ParamValue | None:
    """El valor por defecto de ``key`` (ADOPTADO; ``None`` en la altura de banco, que no
    tiene)."""
    return param(key).default


# --- Las fases y los avances (spec 022, T03; plan 022 §5.2.2; ADR-0027) ----------------------------

REPORT_TOLERANCE = "res.phases.report_tol_m2"
"""Umbral (m²) para dar un hueco, un solape o un área desfasada de una capa de fases (RF-022-04; D-6)."""
MAGNITUDES: tuple[str, ...] = ("t", "m3")
"""La magnitud que calibra la producción (D-4): toneladas de útil in situ (por defecto) o m³ de desmonte."""
PERIOD_MODES: tuple[str, ...] = ("years", "target", "rest")
"""El modo de un periodo (RF-022-08): «por duración» (años), «por objetivo» (t o m³) o «el resto»."""
FRONT_MODES: tuple[str, ...] = ("azimuth", "distance")
"""El modo de un frente (RF-022-10): por azimut o por distancia por el recinto."""

_022_D6 = "Spec 022, D-6: sin valor por defecto; lo declara una persona con su tipo y su origen (Samuel, IMGA, 26/11/2026)"
_022_D6_REPORT = ("Spec 022, D-6: 0,01 m² para dar un hueco, un solape o un área desfasada; sin confirmar (Samuel, IMGA, "
                  "26/11/2026)")
_022_STEP = ("Plan 022 §5.2.2 y P-4: el paso de la malla de la partición es el de la rejilla del proyecto (algoritmo); sin valor "
             "es ese paso y lo resuelve el dominio (Samuel, IMGA, 26/11/2026)")
_022_PLAN = ("Spec 022, RF-022-08 a 10: sin valor por defecto; lo declara una persona al definir el plan, con su tipo y su origen "
             "(Samuel, IMGA, 26/11/2026)")
_022_D4 = ("Spec 022, D-4: toneladas de útil in situ de la columna de materiales (011), o m³ de desmonte si se elige; sin "
           "confirmar (Samuel, IMGA, 26/11/2026)")
_022_D5 = "Spec 022, D-5: 0,5 % del objetivo de cada periodo; sin confirmar (Samuel, IMGA, 26/11/2026)"
_022_D19 = ("Spec 022, D-19: 365,25 días por año para las fechas de fin y las duraciones en años (t/año no se convierte a días: "
            "core/units.py); sin confirmar (Samuel, IMGA, 26/11/2026)")
_022_D7 = "Spec 022, D-7 y D-18: sin valor por defecto; lo declara una persona (Samuel, IMGA, 26/11/2026)"
_032_RAMPS = ("Spec 032, RF-032-22 (DIFF-022j de la 022, aprobada con D-12): las rampas por guía del frente en el periodo, por los códigos de sus "
              "definiciones de rampa (des_pit_ramp), separados por comas; sin valor, ninguna; las añade «Rampa por guía…» (Samuel, IMGA, 02/12/2026)")
_022_ZREF = ("Plan 022 §5.2.2 y P-6: la cota de referencia del frente es CALCULADA (el ancla por encima del máximo de la partida "
             "en su dominio); este valor, sin él, es esa y, con él, la que fija una persona (Samuel, IMGA, 26/11/2026)")


class PhaseParam(StrEnum):
    """Los seis valores de las reglas de una partición: el último segmento de ``res.phases.{c}.<valor>`` (RF-022-02, 06)."""

    DILATION = "dilation_m"
    EXTENSION = "extension_m"
    MIN_WIDTH = "min_width_m"
    MIN_AREA = "min_area_m2"
    SIMPLIFY = "simplify_m"
    STEP = "step_m"


class PlanParam(StrEnum):
    """Los nueve valores de un plan (la producción, una por magnitud: ``production_t`` y ``production_m3``; la que se lee la elige ``magnitude``, D-4): el último segmento de ``res.plan.{p}.<valor>`` (RF-022-08, 09, 12, 16, 21)."""

    START_DATE = "start_date"
    PRODUCTION_T = "production_t"
    PRODUCTION_M3 = "production_m3"
    MAGNITUDE = "magnitude"
    DAYS_PER_YEAR = "days_per_year"
    TOLERANCE = "tolerance_pct"
    RESTORE_LAG = "restore_lag_m"
    RESTORE_ANGLE = "restore_angle_deg"
    TURN_RADIUS = "turn_radius_m"


class PeriodParam(StrEnum):
    """Los cuatro valores de un periodo: ``res.plan.{p}.per.{i}.<valor>`` (RF-022-08); el objetivo, uno por magnitud (``target_t`` o ``target_m3``, D-4)."""

    MODE = "mode"
    YEARS = "years"
    TARGET_T = "target_t"
    TARGET_M3 = "target_m3"


class FrontParam(StrEnum):
    """Los seis valores de un frente: ``res.plan.{p}.front.{f}.<valor>`` (RF-022-10, 11)."""

    AZIMUTH = "azimuth_deg"
    Z_REF = "z_ref_m"
    PROFILE = "profile"
    FINAL = "final"
    START = "start"
    MODE = "mode"


_EXCLUDED_MAXIMUM = frozenset({PlanParam.RESTORE_ANGLE.value, FrontParam.AZIMUTH.value})
"""Los valores cuyo máximo está **excluido** (el ángulo de (0; 90) y el azimut de [0; 360)): ``ParamDef`` no lo sabe decir."""


def _plan_param(key: str, value_type: str, unit: str, default: ParamValue | None, minimum: float | None,
                maximum: float | None, rfs: tuple[str, ...], source: str, label: str, *,
                min_exclusive: bool = False, choices: tuple[str, ...] = (), kind: str | None = None,
                source_kind: str | None = None, scope: str = "version") -> ParamDef:
    """El ``ParamDef`` de ``key``: sin valor por defecto es HIPÓTESIS de origen ``person``; con él, ADOPTADO de origen ``algorithm``."""
    return ParamDef(key, value_type, unit, default, minimum, maximum, rfs, source, min_exclusive=min_exclusive,
                    allow_empty=default is None, choices=choices,
                    kind=kind or ("HIPÓTESIS" if default is None else "ADOPTADO"),
                    source_kind=source_kind or ("person" if default is None else "algorithm"), scope=scope,
                    label_msgid=label)


def _plan_family(pattern: str, value_type: str, unit: str, default: ParamValue | None, minimum: float | None,
                 maximum: float | None, rfs: tuple[str, ...], source: str, label: str, *,
                 min_exclusive: bool = False, choices: tuple[str, ...] = (), kind: str | None = None,
                 source_kind: str | None = None) -> ParamFamily:
    """La familia ``pattern`` (de versión) con la plantilla de clave del patrón sin llaves (``res.plan.p.production_t``)."""
    template = _plan_param(pattern.replace("{", "").replace("}", ""), value_type, unit, default, minimum, maximum, rfs,
                           source, label, min_exclusive=min_exclusive, choices=choices, kind=kind,
                           source_kind=source_kind)
    return ParamFamily(pattern, template)


PLAN_DEFINITIONS: tuple[ParamDef, ...] = (
    _plan_param(REPORT_TOLERANCE, "float", "m2", 0.01, 0.0, None, ("RF-022-04",), _022_D6_REPORT,
                "Reporting threshold for gaps, overlaps and stale areas", min_exclusive=True, scope="project"),
)
"""Los parámetros **del proyecto** de la spec 022 (plan 022 §5.2.2): el umbral de informe de la partición. Van aparte de :data:`DEFINITIONS` (los de la 011);
``bl`` los registra junto a ellos."""

PLAN_PARAMS: Mapping[str, ParamDef] = index_definitions(PLAN_DEFINITIONS)
"""Los parámetros del proyecto de la spec 022 por clave (solo lectura)."""

PLAN_FAMILIES: tuple[ParamFamily, ...] = (
    # Las reglas de una partición de fases (RF-022-02, 06; D-6): sin valor por defecto
    _plan_family("res.phases.{c}.dilation_m", "float", "m", None, 0.0, None, ("RF-022-02",), _022_D6,
                 "Dilation of the marks"),
    _plan_family("res.phases.{c}.extension_m", "float", "m", None, 0.0, None, ("RF-022-02",), _022_D6,
                 "Extension of the phases up to the boundary"),
    _plan_family("res.phases.{c}.min_width_m", "float", "m", None, 0.0, None, ("RF-022-02", "RF-022-03"), _022_D6,
                 "Minimum width of a phase", min_exclusive=True),
    _plan_family("res.phases.{c}.min_area_m2", "float", "m2", None, 0.0, None, ("RF-022-02", "RF-022-03"), _022_D6,
                 "Minimum area of a phase remnant", min_exclusive=True),
    _plan_family("res.phases.{c}.simplify_m", "float", "m", None, 0.0, None, ("RF-022-06",), _022_D6,
                 "Simplification tolerance of the phase boundaries", min_exclusive=True),
    _plan_family("res.phases.{c}.step_m", "float", "m", None, 0.0, None, ("RF-022-01",), _022_STEP,
                 "Grid step of the partition", min_exclusive=True, kind="ADOPTADO", source_kind="algorithm"),
    # El plan (RF-022-08, 09, 12, 16, 21; D-4 a D-7, D-19)
    _plan_family("res.plan.{p}.start_date", "text", "-", None, None, None, ("RF-022-08", "RF-022-09"), _022_PLAN,
                 "Start date of the plan"),
    _plan_family("res.plan.{p}.production_t", "float", "t/yr", None, 0.0, None, ("RF-022-08", "RF-022-09"), _022_PLAN,
                 "Yearly production of the plan, in tonnes", min_exclusive=True),
    _plan_family("res.plan.{p}.production_m3", "float", "m3/yr", None, 0.0, None, ("RF-022-08", "RF-022-09"), _022_PLAN,
                 "Yearly production of the plan, in cubic metres", min_exclusive=True),
    _plan_family("res.plan.{p}.magnitude", "text", "-", "t", None, None, ("RF-022-08", "RF-022-12"), _022_D4,
                 "Magnitude the production calibrates", choices=MAGNITUDES),
    _plan_family("res.plan.{p}.days_per_year", "float", "d", 365.25, 0.0, None, ("RF-022-09",), _022_D19,
                 "Days per year of the plan", min_exclusive=True),
    _plan_family("res.plan.{p}.tolerance_pct", "float", "%", 0.5, 0.0, 100.0, ("RF-022-12",), _022_D5,
                 "Calibration tolerance of the advances", min_exclusive=True),
    _plan_family("res.plan.{p}.restore_lag_m", "float", "m", None, 0.0, None, ("RF-022-16",), _022_D7,
                 "Lag of the progressive restoration"),
    _plan_family("res.plan.{p}.restore_angle_deg", "float", "deg", None, 0.0, 90.0, ("RF-022-16",), _022_D7,
                 "Transition angle of the restoration", min_exclusive=True),
    _plan_family("res.plan.{p}.turn_radius_m", "float", "m", None, 0.0, None, ("RF-022-21",), _022_D7,
                 "Turnaround radius of the haul roads", min_exclusive=True),
    # Un periodo (RF-022-08)
    _plan_family("res.plan.{p}.per.{i}.mode", "text", "-", None, None, None, ("RF-022-08",), _022_PLAN,
                 "Mode of the period", choices=PERIOD_MODES),
    _plan_family("res.plan.{p}.per.{i}.years", "float", "yr", None, 0.0, None, ("RF-022-08", "RF-022-09"), _022_PLAN,
                 "Duration of the period", min_exclusive=True),
    _plan_family("res.plan.{p}.per.{i}.target_t", "float", "t", None, 0.0, None, ("RF-022-08", "RF-022-09"), _022_PLAN,
                 "Target of the period, in tonnes", min_exclusive=True),
    _plan_family("res.plan.{p}.per.{i}.target_m3", "float", "m3", None, 0.0, None, ("RF-022-08", "RF-022-09"), _022_PLAN,
                 "Target of the period, in cubic metres", min_exclusive=True),
    # Un frente (RF-022-10, 11)
    _plan_family("res.plan.{p}.front.{f}.azimuth_deg", "float", "deg", None, 0.0, 360.0, ("RF-022-10", "RF-022-11"),
                 _022_PLAN, "Advance azimuth of the front"),
    _plan_family("res.plan.{p}.front.{f}.z_ref_m", "float", "m", None, -1000.0, 10000.0, ("RF-022-11",), _022_ZREF,
                 "Reference elevation of the front", kind="ADOPTADO"),
    _plan_family("res.plan.{p}.front.{f}.profile", "text", "-", None, None, None, ("RF-022-10",), _022_PLAN,
                 "Bench profile of the front"),
    _plan_family("res.plan.{p}.front.{f}.final", "text", "-", None, None, None, ("RF-022-11",), _022_PLAN,
                 "Final surface of the front"),
    _plan_family("res.plan.{p}.front.{f}.start", "text", "-", None, None, None, ("RF-022-10",), _022_PLAN,
                 "Start line of the front"),
    _plan_family("res.plan.{p}.front.{f}.mode", "text", "-", None, None, None, ("RF-022-10",), _022_PLAN,
                 "Mode of the front", choices=FRONT_MODES),
    # El reparto de un frente en un periodo (RF-022-10)
    _plan_family("res.plan.{p}.share.{f}.{i}", "float", "%", None, 0.0, 100.0, ("RF-022-10",), _022_PLAN,
                 "Share of the front in the period"),
    # Las rampas por guía de un frente en un periodo (spec 032, T31; RF-032-22 con la DIFF-022j): un texto con los códigos de sus definiciones
    _plan_family("res.plan.{p}.ramps.{f}.{i}", "text", "-", None, None, None, ("RF-022-11", "RF-032-22"), _032_RAMPS,
                 "Guided ramps of the front in the period"),
)
"""Las 27 familias de versión de la spec 022 (plan 022 §5.2.2) en su orden: las 26 de la 022 y, la última, la de las rampas por guía de un avance (spec 032, T31; DIFF-022j). Van aparte de :data:`FAMILIES` (las de la 011); ``bl`` las registra junto a ellas."""


def _code(code: object, what: str) -> str:
    if not isinstance(code, str) or _CODE.fullmatch(code) is None:
        raise ValueError(f"el código {what} {code!r} no es [a-z][a-z0-9_]* (D-18)")
    return code


def _last(kind: type[StrEnum], value: StrEnum | str, what: str) -> str:
    try:
        return kind(value).value
    except ValueError:
        raise ValueError(f"«{value}» no es un valor {what} (es uno de {', '.join(item.value for item in kind)})") from None


def phase_key(code: str, param: PhaseParam | str) -> str:
    """La clave del valor ``param`` de las reglas de la partición ``code`` (``res.phases.fases_1.dilation_m``); :class:`ValueError` si el código
    no es ``[a-z][a-z0-9_]*`` o ``param`` no es de las reglas (un error del programa)."""
    return f"res.phases.{_code(code, 'de la partición')}.{_last(PhaseParam, param, 'de las reglas de fases')}"


def plan_key(code: str, param: PlanParam | str) -> str:
    """La clave del valor ``param`` del plan ``code`` (``res.plan.plan_1.production_t``)."""
    return f"res.plan.{_code(code, 'del plan')}.{_last(PlanParam, param, 'del plan')}"


def period_key(plan: str, period: str, param: PeriodParam | str) -> str:
    """La clave del valor ``param`` del periodo ``period`` del plan ``plan`` (``res.plan.plan_1.per.a1.years``)."""
    return (f"res.plan.{_code(plan, 'del plan')}.per.{_code(period, 'del periodo')}."
            f"{_last(PeriodParam, param, 'de un periodo')}")


def front_key(plan: str, front: str, param: FrontParam | str) -> str:
    """La clave del valor ``param`` del frente ``front`` del plan ``plan`` (``res.plan.plan_1.front.oeste.azimuth_deg``)."""
    return (f"res.plan.{_code(plan, 'del plan')}.front.{_code(front, 'del frente')}."
            f"{_last(FrontParam, param, 'de un frente')}")


def share_key(plan: str, front: str, period: str) -> str:
    """La clave del reparto (%) del frente ``front`` en el periodo ``period`` del plan ``plan`` (``res.plan.plan_1.share.oeste.a1``)."""
    return f"res.plan.{_code(plan, 'del plan')}.share.{_code(front, 'del frente')}.{_code(period, 'del periodo')}"


def ramps_key(plan: str, front: str, period: str) -> str:
    """La clave de las rampas por guía (spec 032, T31; RF-032-22) del frente ``front`` en el periodo ``period`` del plan ``plan`` (``res.plan.plan_1.ramps.oeste.a1``): un texto con los códigos de
    sus definiciones de rampa (``des_pit_ramp``) separados por comas, en su orden; sin valor, ninguna."""
    return f"res.plan.{_code(plan, 'del plan')}.ramps.{_code(front, 'del frente')}.{_code(period, 'del periodo')}"


def check_value(key: str, value: object) -> ParamValue | None:
    """El valor ``value`` de la clave ``key`` (una de :data:`PLAN_PARAMS` o de :data:`PLAN_FAMILIES`), ya comprobado y normalizado
    (:meth:`ParamDef.check`), con el extremo **excluido** del ángulo de transición (90°) y del azimut (360°), que ``ParamDef`` no sabe
    excluir. :class:`~core.params.ParamError` ``core.param_out_of_range``, ``core.param_not_number``… con la clave y el rango;
    :class:`KeyError` si la clave no es de la spec 022 (un error del programa)."""
    defn = PLAN_PARAMS.get(key)
    if defn is None:
        for family in PLAN_FAMILIES:
            if family.match(key) is not None:
                defn = family.concrete(key)
                break
    if defn is None:
        raise KeyError(f"«{key}» no es un parámetro de las fases ni del plan de avances (reserves/params.py)")
    checked = defn.check(value)
    if (isinstance(checked, float) and defn.maximum is not None and key.rpartition(".")[2] in _EXCLUDED_MAXIMUM
            and math.isfinite(checked) and checked >= defn.maximum):
        raise ParamError("core.param_out_of_range", key=key, value=value, unit=defn.unit,
                         range=defn.range_text().replace("]", ")", 1))
    return checked



# --- El balance de tierras (spec 031, T03; plan 031 §5.2.2; ADR-0027; D-2, H-21) ---------------------------------------------------------

class BalanceParam(StrEnum):
    """Los dos valores declarados de un periodo del balance: el último segmento de ``res.balance.{b}.adj.{p}.<valor>`` (RF-031-09; H-21): los excedentes de las compensaciones y la
    re-excavación interna, ambos en m³ y **sumando a lo que hay que colocar** (el signo es el de la ecuación)."""

    SURPLUS = "surplus_m3"
    REEXCAVATION = "reexcavation_m3"


_031_H21 = ("Spec 031, RF-031-09 y H-21: sin valor por defecto; lo declara una persona por periodo, con su tipo (ADOPTADO o HIPÓTESIS) y su origen; sin fuente automática; suma a lo que hay "
            "que colocar (Samuel, IMGA, 29/11/2026)")

BALANCE_FAMILIES: tuple[ParamFamily, ...] = (
    _plan_family("res.balance.{b}.adj.{p}.surplus_m3", "float", "m3", None, 0.0, None, ("RF-031-09",), _031_H21, "Surplus of the compensations in the period"),
    _plan_family("res.balance.{b}.adj.{p}.reexcavation_m3", "float", "m3", None, 0.0, None, ("RF-031-09",), _031_H21, "Internal re-excavation in the period"),
)
"""Las dos familias de versión de los ajustes declarados de un balance (plan 031 §5.2.2), en su orden: ``{b}`` es el código del balance y ``{p}``, el del periodo. **Sin valor por defecto**
(HIPÓTESIS hasta que una persona los declara). El K y los porcentajes **no se duplican aquí** (D-2): son los de la 011 (:data:`FAMILIES`). Van aparte de :data:`FAMILIES` y de
:data:`PLAN_FAMILIES` (como estas de las de la 011); ``bl`` las registra junto a ellas."""


def balance_key(code: str, period: str, param: BalanceParam | str) -> str:
    """La clave del valor ``param`` del periodo ``period`` del balance ``code`` (``res.balance.plan_a.adj.p2.surplus_m3``). :class:`ValueError` si el código del balance o del periodo no es
    ``[a-z][a-z0-9_]*`` o ``param`` no es un valor de los ajustes (un error del programa)."""
    return (f"res.balance.{_code(code, 'del balance')}.adj.{_code(period, 'del periodo')}."
            f"{_last(BalanceParam, param, 'de los ajustes de un balance')}")


def check_balance_value(key: str, value: object) -> ParamValue | None:
    """El valor ``value`` de la clave ``key`` (una de :data:`BALANCE_FAMILIES`), ya comprobado y normalizado (:meth:`ParamDef.check`): un real finito ≥ 0 o ``None`` (sin declarar: el
    cálculo lo dice y no supone cero). :class:`~core.params.ParamError` ``core.param_out_of_range``, ``core.param_not_number``… con la clave y el rango; :class:`KeyError` si la clave no es de
    los ajustes de un balance (un error del programa)."""
    for family in BALANCE_FAMILIES:
        if family.match(key) is not None:
            return family.concrete(key).check(value)
    raise KeyError(f"«{key}» no es un ajuste declarado de un balance de tierras (reserves/params.py)")
