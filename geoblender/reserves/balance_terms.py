# SPDX-License-Identifier: GPL-3.0-or-later
"""Los términos del balance de tierras (spec 031, T12; HU-031-2; RF-031-09, 10, 19; plan 031 §5.4 A8, H-4, H-5, H-21; ADR-0035; RF-011-16, 17, 21).

**Qué es.** El cálculo de A8, **sin proyecto**: de lo ya leído (el estéril in situ de cada periodo por unidad, la columna de materiales, los K y porcentajes resueltos de la 011, lo que colocan las demás
entidades de relleno y los ajustes declarados) da los :class:`~reserves.balance_model.Terms` del balance con su tipo y procedencia. No lee ningún proyecto ni importa nada de ``design`` (P-2: la capacidad
de un destino es un dato que lee T13 por su papel; la lista cerrada de cifras de relleno de abajo está **escrita aquí** y una prueba la cruza con ``design.provenance``).

- **El estéril in situ por unidad y periodo** (:class:`~reserves.balance_model.PeriodVolumes`): el de una cubicación por unidades (``res_vol_``) o el de un periodo del plan de avances de la 022
  (``res_adv_``, H-3); solo cuenta el de papel **estéril** (una unidad compuesta aporta solo sus componentes estériles, por sus porcentajes: ``unidad.componente``). Un útil, una unidad que no es de la
  columna o un periodo que no es del plan son errores del programa (``ValueError``: la preparación rechazó antes con su causa).
- **El K y el esponjado, con el motor de la 011** (:func:`~reserves.tonnage.tonnage`: el cálculo de ``res.tonnage``, ``volumes.tonnage_outputs``; **bit a bit**, ni una línea de cálculo propia: la fila
  de cada unidad da ``V·K``). El K es el que dan los ``params`` ya resueltos (versión → proyecto, RF-011-21): su origen es el ``scope`` del ``ResolvedParam`` o, si no, el de ``k_origin``, y sale como una
  nota por unidad. Una unidad **suelta** no se esponja y cuenta tal cual (H-4: aunque la 011 tenga un K para pesarla; ``k`` ``None``, ``swollen == insitu``).
- **Sin K, sin esponjado ni diferencia** (RF-031-10, RF-011-17): una unidad estéril in situ con volumen y sin K deja ``swollen_m3`` y ``available_m3`` de ese periodo en ``None`` y ``difference`` en
  ``None``; el aviso ``res.balance_k_missing`` dice la unidad, **el parámetro por su nombre** (:class:`~reserves.messages.Named`: nunca su clave, UI-08) y el volumen que se queda sin esponjar; **nunca se
  supone un K** (ni 1,0 ni el de otra unidad). Una unidad sin volumen no necesita K (011).
- **Los ajustes declarados** (``surplus_m3``, ``reexcavation_m3``; H-21): solo suman si el periodo los declara (una fila de ``res_balplan_adj``); un valor sin declarar de un periodo que declara no
  cuenta y lo dice (``res.balance_adjust_missing``); un periodo que no declara no avisa.
- **Lo que colocan las demás entidades de relleno** (``O_p``, H-5) y **la lista cerrada de cifras de relleno** (:data:`FILL_FIGURES`, fijada aquí contra el código de la 013 a la 016): por su periodo
  (:func:`assign_uses` aplica ``res_balplan_use``); sin periodo, cuenta solo en el total del plan y lo dice (``res.balance_other_fill_no_period``).
- **La ecuación** (:func:`difference` y :func:`equation_residual`): ``Diferencia_p = Disponible_p − Colocado_p`` con ``Colocado_p = Σ_d colocado_{d,p} + O_p`` y ``Disponible_p + arrastre_{p−1} =
  Colocado_p + arrastre_p − falta_p``: los dos lados son sumas de los mismos términos, así que cuadra a ≤ 10⁻⁹ relativo **por construcción**.

Python puro (nivel 9); las entradas solo se leen; mismas entradas, mismos bits.
"""

from __future__ import annotations

import dataclasses
import math
import numbers
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from ..core.params import ResolvedParam
from .balance_model import (
    K_SOURCES,
    Adjustment,
    BalanceCode,
    BalanceFinding,
    FillUse,
    FindingCode,
    NoteCode,
    OtherFill,
    PeriodTerms,
    PeriodVolumes,
    Terms,
    UnitTerm,
)
from .materials import MaterialColumn, Role, State
from .messages import Fixed, Named, ResError
from .params import BalanceParam, swell_key
from .tonnage import ALL_DOMAINS, MissingParameter, TonnageRow, UnitVolume, tonnage

__all__ = [
    "ADJUSTMENT_NAMES",
    "FILL_FIGURES",
    "FillFigure",
    "TermsResult",
    "assign_uses",
    "difference",
    "equation_residual",
    "fill_figures",
    "is_fill_figure",
    "terms",
    "total_other_fill_m3",
]


# --- La lista cerrada de cifras de relleno (RF-031-09, H-5) -----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FillFigure:
    """Una cifra de relleno de la 013 a la 016 que cuenta el balance (H-5): su clave (``des.plat_fill_m3``), los tipos de operación de ``design`` que la dejan (``op_types``), el ``kind`` de la
    entidad (``platform``; ``""`` si es de un diseño con nombre y no de una entidad), el prefijo de su código (``PLT``; ``""`` sin entidad) y su nombre para una persona en los dos idiomas (UI-08).
    Una cifra de un **diseño con nombre** (``des.fill_m3`` del escalonado y del «solo relleno») no es de una entidad con código y no cabe en un ``OtherFill`` (``by_entity`` falso): el modelo de la
    T04 pide un código de entidad en cada uno (hallazgo de la T12)."""

    key: str
    op_types: tuple[str, ...]
    kind: str
    prefix: str
    name_es: str
    name_en: str

    @property
    def by_entity(self) -> bool:
        """Si es la cifra de una entidad (tiene su código) y no de un diseño con nombre."""
        return bool(self.kind)


FILL_FIGURES: tuple[FillFigure, ...] = (
    FillFigure("des.fill_m3", ("des.stepped_design", "des.fill_only"), "", "", "Relleno de un diseño", "Fill of a design"),
    FillFigure("des.plat_fill_m3", ("des.platform",), "platform", "PLT", "Relleno de la huella de una plataforma", "Fill of the footprint of a platform"),
    FillFigure("des.edge_fill_m3", ("des.platform",), "platform", "PLT", "Relleno del borde de una plataforma", "Fill of the edge of a platform"),
    FillFigure("des.btr_volume_m3", ("des.buttress",), "buttress", "BTR", "Volumen de un contrafuerte", "Volume of a buttress"),
    FillFigure("des.bdy_volume_m3", ("des.body",), "body", "BDY", "Volumen de un cuerpo apoyado", "Volume of a supported body"),
)
"""**La lista cerrada** de las cifras de relleno que cuenta el balance (RF-031-09, H-5), fijada contra ``design.provenance`` (una prueba lo cruza): el relleno de un diseño (013, y el «solo relleno» de
la 014), el de la huella y el del borde de una plataforma (015; son disjuntos: se suman) y el volumen de un contrafuerte y de un cuerpo apoyado (016). **No están** las pistas (017: ``des.road_fill_m3``) ni
las cortas (018), que RF-031-09 no nombra: una cifra más es un cambio de la spec."""


def fill_figures(kind: str) -> tuple[str, ...]:
    """Las claves de las cifras de relleno de las entidades de tipo ``kind`` (``platform``), en el orden de la lista; vacío si el tipo no rellena (o es de un diseño con nombre)."""
    return tuple(item.key for item in FILL_FIGURES if item.by_entity and item.kind == kind)


def is_fill_figure(key: str) -> bool:
    """Si ``key`` es una de las cifras de relleno de la lista cerrada."""
    return any(item.key == key for item in FILL_FIGURES)


def _entity_figure_names(language: str) -> str:
    return ", ".join(item.name_en if language == "en" else item.name_es for item in FILL_FIGURES if item.by_entity)


def _check_fill(fill: OtherFill) -> None:
    """La cifra de ``fill`` (si la dice) es una de la lista de una entidad y del tipo de su código; :class:`ValueError` si no."""
    if not fill.figure:
        return
    found = next((item for item in FILL_FIGURES if item.key == fill.figure), None)
    if found is None:
        raise ValueError(f"«{fill.figure}» no es una cifra de relleno que cuente el balance (lo colocado por {fill.entity}): {', '.join(item.key for item in FILL_FIGURES if item.by_entity)}")
    if not found.by_entity:
        raise ValueError(f"«{fill.figure}» es de un diseño con nombre y no de una entidad con código ({fill.entity})")
    if not fill.entity.startswith(found.prefix + "-"):
        raise ValueError(f"«{fill.figure}» es una cifra de {found.prefix}-nnn y {fill.entity} es de otro tipo de entidad ({found.prefix})")


def assign_uses(balance: str, fills: Iterable[OtherFill], uses: Iterable[FillUse]) -> tuple[OtherFill, ...]:
    """Lo que colocan las demás entidades (``fills``: cada cifra leída de cada entidad, con ``period`` vacío) con el periodo que les da ``res_balplan_use`` (``uses``; RF-031-15, H-5): cada cifra
    de una entidad toma el periodo de su uso; la que no tiene uso, o tiene uno sin periodo, queda **sin periodo** (cuenta solo en el total del plan). En el orden de ``fills``; las entradas no cambian.

    ``res.balance_other_fill_unknown`` (:class:`~reserves.messages.ResError`) si un uso es de una entidad de la que no se leyó ninguna cifra de relleno (con las cifras que cuenta el balance por su
    nombre); :class:`ValueError` si una cifra no es de la lista cerrada o no es del tipo de su entidad."""
    found = tuple(fills)
    for fill in found:
        _check_fill(fill)
    periods = {use.entity: use.period for use in uses}
    known = {fill.entity for fill in found}
    for entity in periods:
        if entity not in known:
            figures = Named(_entity_figure_names("es"), _entity_figure_names("en"))
            raise ResError(BalanceCode.OTHER_FILL_UNKNOWN.value, obj=f"Balance «{balance}»", field="usos", value=entity, balance=balance, entity=entity, figures=figures)
    return tuple(dataclasses.replace(fill, period=periods.get(fill.entity, "")) for fill in found)


# --- Los términos (A8) ---------------------------------------------------------------------------------------------------------


ADJUSTMENT_NAMES: Mapping[str, tuple[str, str]] = {
    BalanceParam.SURPLUS.value: ("los excedentes de las compensaciones", "the surplus of the compensations"),
    BalanceParam.REEXCAVATION.value: ("la re-excavación interna", "the internal re-excavation"),
}
"""El nombre de cada ajuste declarado en español y en inglés, para el aviso de que no se declaró (UI-08: nunca la clave del parámetro)."""


@dataclass(frozen=True, slots=True)
class TermsResult:
    """El resultado de :func:`terms` (A8): los ``terms`` del balance, los parámetros que faltan (``missing``: el aviso de la 011, uno por unidad o componente estéril in situ con volumen y sin K) y los
    ``findings`` (avisos: ``res.balance_k_missing``, ``res.balance_adjust_missing``, ``res.balance_other_fill_no_period``; y las notas de dónde sale cada K, ``res.balance_k_from_*``), **nunca errores**:
    no impiden crear el balance."""

    terms: Terms
    missing: tuple[MissingParameter, ...] = ()
    findings: tuple[BalanceFinding, ...] = ()


def _periods(periods: Iterable[str]) -> tuple[str, ...]:
    found = tuple(periods)
    if not found:
        raise ValueError("el balance necesita al menos un periodo")
    for code in found:
        if not isinstance(code, str) or not code.strip():
            raise ValueError(f"el código de un periodo es un texto con contenido, no {code!r}")
    if len(set(found)) != len(found):
        raise ValueError("un periodo aparece una sola vez")
    return found


def _volumes_by_period(volumes: Iterable[PeriodVolumes], codes: Sequence[str]) -> dict[str, PeriodVolumes]:
    found: dict[str, PeriodVolumes] = {}
    for item in volumes:
        if not isinstance(item, PeriodVolumes):
            raise TypeError(f"los volúmenes de un periodo son un PeriodVolumes, no {item!r}")
        if item.period not in codes:
            raise ValueError(f"los volúmenes del periodo «{item.period}» no son de un periodo del balance ({', '.join(codes)})")
        if item.period in found:
            raise ValueError(f"los volúmenes del periodo «{item.period}» aparecen más de una vez")
        found[item.period] = item
    return found


def _adjustments_by_period(adjustments: Iterable[Adjustment], codes: Sequence[str]) -> dict[str, Adjustment]:
    found: dict[str, Adjustment] = {}
    for item in adjustments:
        if not isinstance(item, Adjustment):
            raise TypeError(f"un ajuste es un Adjustment, no {item!r}")
        if item.period not in codes:
            raise ValueError(f"los ajustes del periodo «{item.period}» no son de un periodo del balance ({', '.join(codes)})")
        if item.period in found:
            raise ValueError(f"los ajustes del periodo «{item.period}» se declaran más de una vez")
        found[item.period] = item
    return found


def _fills_by_period(others: Iterable[OtherFill], codes: Sequence[str]) -> tuple[dict[str, list[OtherFill]], list[OtherFill]]:
    by_period: dict[str, list[OtherFill]] = {code: [] for code in codes}
    unassigned: list[OtherFill] = []
    for fill in others:
        if not isinstance(fill, OtherFill):
            raise TypeError(f"lo que coloca otra entidad es un OtherFill, no {fill!r}")
        _check_fill(fill)
        if not fill.period:
            unassigned.append(fill)
        elif fill.period in by_period:
            by_period[fill.period].append(fill)
        else:
            raise ValueError(f"lo que coloca «{fill.entity}» es del periodo «{fill.period}», que no es de un periodo del balance ({', '.join(codes)})")
    return by_period, unassigned


def _shown(column: MaterialColumn, row: TonnageRow) -> str:
    """El nombre para una persona de lo que pesa por sí mismo: la unidad o ``Unidad ▸ Componente``."""
    unit = column.unit(row.unit)
    if row.component is None:
        return unit.shown
    for component in unit.components:
        if component.code == row.component:
            return f"{unit.shown} ▸ {component.name.strip() or component.code}"
    return unit.shown


def _number(value: object) -> float | None:
    """El valor de un parámetro ya resuelto (un número o el ``ResolvedParam`` que anota la operación); ``None`` si no está declarado."""
    if isinstance(value, ResolvedParam):
        value = value.value
    if value is None or isinstance(value, bool) or not isinstance(value, numbers.Real):
        return None
    return float(value)


def _source_of(value: object, key: str, origin: Mapping[str, str]) -> str:
    """De dónde sale el K: el ``scope`` del ``ResolvedParam`` (``version`` o ``project``) o, si no, ``origin``; ``""`` si no se sabe."""
    found = value.scope if isinstance(value, ResolvedParam) else origin.get(key, "")
    return found if found in K_SOURCES else ""


@dataclass(slots=True)
class _Gathered:
    """Lo que se junta de todos los periodos para los avisos: lo que falta (por unidad y componente), su volumen y de dónde sale el K de cada una."""

    missing: dict[tuple[str, str | None], MissingParameter]
    lacking_m3: dict[tuple[str, str | None], list[float]]
    sources: dict[tuple[str, str | None], tuple[str, str]]


def _period_units(code: str, units: Mapping[str, float], column: MaterialColumn, params: Mapping[str, object], origin: Mapping[str, str], order: Mapping[str, int],
                  gathered: _Gathered) -> tuple[UnitTerm, ...]:
    """Las unidades estériles de un periodo con ``tonnage`` de la 011 (A8), en el orden de la columna."""
    for unit_code in units:
        if unit_code not in order:
            raise ValueError(f"«{unit_code}» no es una unidad de la columna de materiales (periodo «{code}»)")
        if column.unit(unit_code).role == Role.USEFUL:
            raise ValueError(f"«{unit_code}» es útil: no va en el estéril del balance (periodo «{code}»)")
    if not units:
        return ()
    ordered = sorted(units, key=lambda unit: order[unit])
    result = tonnage([UnitVolume(ALL_DOMAINS, None, unit, units[unit]) for unit in ordered], column, params)
    found: list[UnitTerm] = []
    for row in result.rows:
        if row.role != Role.WASTE:
            continue
        label = row.unit if row.component is None else f"{row.unit}.{row.component}"
        key = swell_key(row.unit, row.component)
        slot = (row.unit, row.component)
        if row.state is State.LOOSE:
            found.append(UnitTerm(label, row.volume_m3, None, row.volume_m3, True, ""))
            continue
        k = _number(params.get(key))
        if row.swell_m3 is None:  # volumen sin K: sin esponjado, y nunca se supone uno
            found.append(UnitTerm(label, row.volume_m3, None, None, False, ""))
            gathered.missing.setdefault(slot, MissingParameter(row.unit, row.component, key, _shown(column, row)))
            gathered.lacking_m3.setdefault(slot, []).append(row.volume_m3)
            continue
        source = _source_of(params.get(key), key, origin) if k is not None else ""
        found.append(UnitTerm(label, row.volume_m3, k, row.swell_m3, False, source))
        if row.volume_m3 > 0.0 and source:
            gathered.sources.setdefault(slot, (_shown(column, row), source))
    return tuple(found)


def terms(periods: Iterable[str], volumes: Iterable[PeriodVolumes], column: MaterialColumn, params: Mapping[str, ResolvedParam | float | None],
          others: Iterable[OtherFill] = (), adjustments: Iterable[Adjustment] = (), *, k_origin: Mapping[str, str] | None = None,
          period_names: Mapping[str, str] | None = None) -> TermsResult:
    """Los términos del balance (RF-031-09 y 10; A8): por cada periodo de ``periods`` (**en el orden del plan**), el estéril in situ de cada unidad estéril, su K, el esponjado, los ajustes declarados y
    lo que colocan las demás entidades.

    ``volumes``: el estéril in situ por periodo y unidad (un periodo sin entrada no tiene estéril: disponible 0, como la 011 lo da con ``{}``); ``column``: la columna de materiales; ``params``: los
    valores de la 011 por clave (K y porcentajes, **ya resueltos** versión → proyecto: un número o el ``ResolvedParam`` de la operación); ``others``: lo que colocan las demás entidades de relleno, con
    su periodo (:func:`assign_uses`); ``adjustments``: los periodos que declaran sus excedentes y su re-excavación (``None``: sin declarar, no cuenta y avisa); ``k_origin`` (opcional): de dónde sale
    cada K (clave → ``version`` o ``project``) cuando el valor es un número; ``period_names`` (opcional): el nombre de cada periodo para el texto de un aviso.

    Errores del programa (:class:`ValueError`): un periodo repetido o ninguno, unos volúmenes, ajustes o rellenos de un periodo que no es del balance, un útil o una unidad que no es de la columna en
    el estéril, una cifra de relleno que no es de la lista cerrada, y lo que rechaza la 011 (``res.percent_sum``, un K no válido). Las entradas solo se leen."""
    codes = _periods(periods)
    names = dict(period_names or {})
    origin = dict(k_origin or {})
    by_period = _volumes_by_period(volumes, codes)
    declared = _adjustments_by_period(adjustments, codes)
    fills, unassigned = _fills_by_period(others, codes)
    order = {unit: number for number, unit in enumerate(column.codes)}
    gathered = _Gathered({}, {}, {})
    items: list[PeriodTerms] = []
    findings: list[BalanceFinding] = []
    for code in codes:
        present = by_period.get(code)
        units = _period_units(code, present.units if present is not None else {}, column, params, origin, order, gathered)
        adjustment = declared.get(code)
        surplus = reexcavation = 0.0
        lacking: list[str] = []
        if adjustment is not None:
            for param in BalanceParam:
                value = adjustment.value(param)
                if value is None:
                    lacking.append(param.value)
                    spanish, english = ADJUSTMENT_NAMES[param.value]
                    findings.append(BalanceFinding(FindingCode.ADJUST_MISSING, code, values={"period": names.get(code, code), "parameter": Named(spanish, english)}))
            surplus = adjustment.surplus_m3 or 0.0
            reexcavation = adjustment.reexcavation_m3 or 0.0
        items.append(PeriodTerms(code, units, surplus, reexcavation, tuple(fills[code]), tuple(lacking)))
    k_missing: list[BalanceFinding] = []
    for slot, found in gathered.missing.items():
        volume = Fixed(math.fsum(gathered.lacking_m3[slot]), 1)
        parameter = Named(f"Esponjado (K) de «{found.shown}»", f"Swell (K) of «{found.shown}»")
        k_missing.append(BalanceFinding(FindingCode.K_MISSING, value=volume, values={"unit": found.shown, "parameter": parameter, "value": volume}))
    by_entity: dict[str, float] = {}
    for fill in unassigned:
        by_entity[fill.entity] = by_entity.get(fill.entity, 0.0) + fill.volume_m3
    no_period = [BalanceFinding(FindingCode.OTHER_FILL_NO_PERIOD, value=Fixed(volume, 1), values={"entity": entity, "value": Fixed(volume, 1)}) for entity, volume in by_entity.items()]
    notes = [BalanceFinding(NoteCode.K_FROM_VERSION if source == "version" else NoteCode.K_FROM_PROJECT, values={"unit": shown}) for shown, source in gathered.sources.values()]
    return TermsResult(Terms(tuple(items), tuple(unassigned)), tuple(gathered.missing.values()), (*k_missing, *findings, *no_period, *notes))


def total_other_fill_m3(found: Terms) -> float:
    """Lo que colocan las demás entidades de relleno en **todo el plan** (m³): lo de cada periodo y lo de las entidades sin periodo (H-5)."""
    return math.fsum((*(item.other_fill_m3 for item in found.periods), found.unassigned_m3))


def difference(term: PeriodTerms, placed_m3: float) -> float | None:
    """La diferencia del periodo (RF-031-09): ``Disponible − Colocado`` con ``Colocado = placed_m3 + O`` (``placed_m3``: lo colocado en los destinos); con signo, en m³. ``None`` si falta el K de una unidad
    (sin esponjado no hay diferencia, RF-031-10)."""
    available = term.available_m3
    if available is None:
        return None
    return math.fsum((available, -placed_m3, -term.other_fill_m3))


def equation_residual(term: PeriodTerms, placed_m3: float, carry_in_m3: float, carry_out_m3: float, missing_m3: float = 0.0) -> float | None:
    """El residuo de la ecuación del periodo (RF-031-09): ``(Disponible + arrastre_{p−1}) − (Colocado + O + arrastre_p − falta)`` con ``Colocado = placed_m3``; **0 por construcción** (a ≤ 10⁻⁹
    relativo) cuando ``placed_m3`` es lo colocado y los arrastres y lo que falta son los de A9. ``None`` sin esponjado."""
    available = term.available_m3
    if available is None:
        return None
    return math.fsum((available, carry_in_m3, -placed_m3, -term.other_fill_m3, -carry_out_m3, missing_m3))
