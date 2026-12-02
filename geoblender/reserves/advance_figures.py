# SPDX-License-Identifier: GPL-3.0-or-later
"""Las cifras de un plan de avances: la cubicación de cada avance con la 011 (T22) y la capacidad y el déficit de las escombreras (T18) (spec 022; HU-022-4, HU-022-5; RF-022-20, RF-022-22;
plan 022 §5.4 A11 y A12, §5.7 P-11 y P-12; ADR-0034; CE-022-05, CE-022-06).

**Cubicar cada avance** (T22, RF-022-22, A11; :func:`cubicate_steps` y :func:`cubicate`). Para cada periodo ``k`` se llama **una vez** a :func:`~reserves.volumes.volume_steps` de la 011 (ni una
línea de cubicación propia) con ``start = E[k − 1]`` (la **partida** para ``k = 1``), ``final = E[k]`` (la excavación combinada del plan, ADR-0034: se cubica la excavación, no el MDT),
**las fases como dominios** (:func:`phase_layer`: una por fase; «Fuera de los dominios» recoge el resto), las rodajas del perfil (:func:`bench_slices`: altura y ancla de ``BenchSpec``) y la columna
de materiales: da fase × banco × unidad (volumen in situ, desmonte, terraplén y áreas) con el cruce hecho en la propia pasada (RF-011-10). **Σ avances = cubicación directa** (partida → ``E[n]``)
porque el desmonte entre excavaciones es aditivo (ADR-0034; con espesor mínimo 0: el umbral de la 011 descarta lo que se mueve menos que él en cada avance y la suma no lo recupera; T24 da esa diferencia,
sin ajustar nada). **Ni toneladas ni K** (T25, P-12, ADR-0034): la cubicación da volúmenes in situ y no lee ninguna densidad ni ningún K (cambiar un K no la rehace); el peso, el esponjado, el estéril × K
y las relaciones los da :mod:`~reserves.advance_tonnage` desde esas mismas filas, con la 011.

Las superficies que lee la 011 son de ficheros (§2.1): ``E[k]`` se escribe **en toda la rejilla del proyecto con** ``NaN`` **fuera de la ventana del plan** como un GeoTIFF temporal del perfil ``project``
(Float64, los mismos bits; :func:`write_surface_steps`, por teselas, con su hash de contenido: el que da su lector) que sirve de ``final`` de ``k`` y de ``start`` de ``k + 1``; son **las mismas
rejillas que guarda T31** (``AdvanceGrid``, papel ``excavation``: ``res_exc_``). La partida y las bases de las unidades se escriben igual si quien llama no las da ya como ficheros del proyecto
(``sources``), y se borran al terminar. Nombres y sitios (final y temporal) por ``grid_paths`` (:func:`temporary_paths`; T31 pasa los del ``ResultWriter``). **Nada a medias**: cerrar el generador a
mitad (Esc) o un fallo borran todos los temporales; al terminar, las excavaciones son de quien recibe el resultado.

**Filas** (P-11): cada fila de la 011 (:class:`~reserves.table.Row`, que **no cambia**: sin dimensión nueva) va en un :class:`AdvanceRow` con las columnas ``avance`` (el periodo) y ``frente``: el frente
al que pertenece la fase (a lo sumo uno: una fase en más de un frente es ``res.advance_domains_overlap``, :func:`phase_fronts`), «—» (:data:`NO_FRONT`) la que no tiene frente y «Fuera de los dominios»,
y «*» (:data:`ALL_FRONTS`) el total. :class:`AdvanceTable` es lo de un avance (o su acumulado, :meth:`AdvanceFigures.cumulative`: la suma de lo aditivo hasta ese periodo, :func:`cumulate`).

**Capacidad y déficit** (T18, RF-022-20):

El estéril que se excava en cada periodo ha de caber, esponjado, en el relleno del hueco y en la escombrera que la persona declare para ese periodo (D-3: superficies de la versión o del
proyecto; aquí no se diseñan). :func:`capacity_report` es **una sola función**, pura y sin proyecto, que usan el resumen de «Calcular» (que avisa **antes** de componer las topografías,
sin impedir crear el plan) y ``res.advance_tonnage`` (que la guarda; T25 y T33). Da, **por periodo y acumulado** (:class:`PeriodCapacity`):

- el **estéril excavado** (m³ in situ) de cada unidad estéril de la columna y su volumen **esponjado**: el mismo de la 011 (:func:`~reserves.tonnage.tonnage`: in situ × K de la unidad,
  versión → proyecto; una unidad **suelta** ya lo está y no se esponja otra vez; una compuesta reparte por los porcentajes de sus componentes). Sin el K de una unidad, **no se inventa
  ninguno**: su estéril sale sin esponjar y el aviso de la 011 (:class:`~reserves.tonnage.MissingParameter`, ``res.density_missing``) lo dice en :attr:`CapacityReport.missing`;
- la **capacidad** (m³) de lo declarado **para ese periodo** (:class:`FillCapacity`: un relleno del hueco o una escombrera, ``Σ peso × máx(0, S − partida) × área de celda`` en su huella,
  :func:`fill_capacity`; ``NaN`` = sin dato) y el **déficit** ``máx(0, esponjado acumulado − capacidad)``. Como lo declarado para un periodo compone solo el MDT de ese periodo (T16: cada
  periodo declara la forma completa), se compara el esponjado **acumulado** hasta el periodo con la capacidad de lo declarado para él; un periodo sin relleno ni escombrera declarados tiene
  **capacidad 0**;
- la **relación estéril/útil** (m³/m³ in situ y t/t) por periodo y acumulada, la de la 011, si se da también el útil (``useful_in_situ_by_unit``); sin material útil, «sin material útil»
  (nota de la 011), nunca un número inventado ni ``NaN``.

El aviso es un **hallazgo** (:class:`~reserves.plan_model.AdvanceFinding`, ``warning``; nunca un error ni impide crear): ``res.advance_capacity_deficit`` en el periodo declarado cuyo
estéril esponjado acumulado pasa de su capacidad (con el estéril, la capacidad y el déficit en m³) y ``res.advance_no_capacity`` en el que no declara nada y tiene estéril acumulado.
Nada se ajusta para cerrar la cuenta. Python puro con numpy (nivel 10); las entradas solo se leen; mismas entradas, mismos bits.

**Las superficies «a dos estados»** (T23, RF-022-23; :func:`area_steps`, :func:`areas` y :func:`period_areas`). Por **fase y avance**, tres áreas (m² y, en la presentación,
ha: :func:`area_ha`, :func:`area_text`): la **afectada sin restaurar** (la celda excavada, ``E < partida − e``, o rellenada o con escombrera, ``MDT > partida + e`` —con el espesor mínimo ``e`` de la
011—, y no restaurada; **las celdas de transición**, la rampa de relleno de la T17 que aún no llega a la superficie restaurada, cuentan como afectadas), la **restaurada** (las celdas del MDT que han
llegado a la superficie restaurada, ``PeriodMdt.reached``, acumuladas: lo restaurado se mantiene) y la **no afectada** (el resto de la fase). Se miden con los **pesos exactos** de cada fase
(:func:`phase_weights`: la fracción de cada celda dentro del polígono de la fase, ``polygons.weights``; una celda de borde pesa solo lo que cae en la fase) y **suman la superficie de la fase**: que
es la de su **geometría** (:func:`phase_area_m2`: la misma cifra que da la partición, ``phases_vector.phase_metrics``; ADR-0034), nunca la suma de celdas, de modo que hay **una sola cifra** de cada
superficie para planos, tablas y memoria. La no afectada es ``geometría − afectada − restaurada`` (lo que la rejilla no cubre de una fase que se sale de ella cuenta como no afectado); una fase cuyos
pesos no suman su geometría a ≤ 10⁻⁹ (si cabe en la rejilla) es un error del programa. Un estado es de **celda entera** (la rejilla no ve más): una celda de borde excavada cuenta, en cada fase que la
toca, la fracción de su superficie que cae en ella. Las áreas salen como filas con el envoltorio de los avances (:class:`AdvanceRow`, :data:`AREA_QUANTITIES`) y como figuras CALCULADO con ámbito de
fase y avance (``res.affected_m2``, ``res.restored_m2``, ``res.unaffected_m2``; :meth:`AdvanceAreas.figures`). Por pasos de ≤ 0,05 s y cancelable; mismas entradas, mismos bits; las entradas no cambian.

**Los momentos** (T24, RF-022-24, RF-011-19; plan 022 §5.4 A14; :func:`moments_steps`, :func:`moments` y :func:`compare_moments`). Al terminar el plan se compara la **suma de sus avances** con la
cubicación **directa** de la partida a la última excavación ``E[n]`` (una sola ``volume_steps`` de la 011 con **las mismas fases como dominios, las mismas rodajas** —las que recuerda
:attr:`AdvanceFigures.slices`— **y la misma columna**), por **fase** (cada una, más «Fuera de los dominios») y por **total**, como momentos de extracción de la 011: ``stages.stages`` sin cambios (D-33:
la 011 no relee superficies; aquí las ``StageTable`` se arman **en memoria** con las filas de la T22 —cada avance es un momento— y las de la directa). ``stages`` solo compara las filas «*» (todos los
dominios), así que cada fase es **otro reparto** de la misma comparación: las filas de esa fase (sin banco ni componente) se presentan a ``stages`` como si fueran las «*» de su tabla (la mínima
envoltura: ``Row`` con el dominio cambiado, ninguna cifra tocada). Da, por fase y por total, el desmonte, el terraplén y el volumen de cada unidad: la suma de los avances (``math.fsum``), la directa, la
**diferencia en m³** (suma − directa, la convención de la 011) y **en %** sobre la directa, y los avisos de la 011 (``res.stages_mismatch`` si |%| pasa de la tolerancia —``res.stages_tolerance_pct`` del
proyecto, un número que se recibe—, ``res.stages_materials_differ`` si la columna de un momento no es la de la directa, una vez por momento). **Ninguna cifra se ajusta para cerrar la diferencia**: con
espesor mínimo 0 la suma de los avances es la directa (ADR-0034); con espesor mínimo ``e`` > 0 la 011 descarta en cada avance lo que se mueve menos que ``e`` y la suma queda **por debajo** de la
directa (hallazgo de T22): esa diferencia real es lo que sale. **Más de** :data:`~reserves.stages.MAX_STAGES` (10) **periodos**: ``stages`` admite hasta 10 momentos, así que los periodos consecutivos
se agrupan en **momentos** de ``⌈n / 10⌉`` periodos (:func:`moment_groups`; cada momento suma lo aditivo de los suyos con ``math.fsum``, y se llama «a1–a3»): la suma y la diferencia no dependen
de la agrupación (solo cambian los valores de cada momento). La directa se escribe como una cubicación aparte (la partida y las bases, en temporales que se borran; la excavación última es la del
plan). Por pasos de ≤ 0,05 s y cancelable; mismas entradas, mismos bits; las entradas no cambian.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import numbers
from collections.abc import Callable, Generator, Iterable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import numpy as np

from ..core.content.encoder import NORMALIZER, ContentDigest, ContentHasher
from ..core.datasets.model import DATASET_DECLARATIONS
from ..core.georef import CrsRef, VerticalRef
from ..core.i18n import format_number
from ..core.params import ResolvedParam
from ..core.project.model import Progress
from ..core.provenance.figures import FigureSpec
from ..gis.content import DIGEST_BLOCK_CELLS, GEOTIFF, raster_header
from ..gis.coverage import signed_area
from ..gis.geotiff import writer
from ..gis.grid import Grid
from ..gis.raster import Raster
from .advance_compose import PeriodMdt, PlanMdt
from .advance_fronts import PlanCalibration
from .materials import MaterialColumn, Role, State
from .messages import Fixed, ResError
from .params import swell_key
from .plan_model import FILL_KINDS, AdvanceFinding, AdvanceGrid, AdvanceJob, Plan
from .polygons import Polygon, domain_edges
from .polygons import weights as cell_weights
from .slices import Slices
from .stages import CUT, FILL, MAX_STAGES, UNIT_VOLUME, Comparison, StageTable, StagesResult, stages
from .surfaces import BAND_ROWS, SurfaceRef, SurfaceSource, grid_source
from .table import COLUMN_NAMES, COLUMNS, Column, Quantity, Row
from .tonnage import ALL_DOMAINS, NO_SWELL, NO_USEFUL, OUTSIDE_DOMAINS, MissingParameter, Ratio, TonnageResult, TonnageRow, UnitVolume, tonnage
from .volumes import (
    FINAL,
    START,
    STEP_BUDGET_S,
    DomainLayer,
    Notice,
    VolumeRequest,
    VolumeResult,
    base_role,
    paced,
    step_budget,
    thickness_role,
    volume_steps,
)

__all__ = [
    "ADVANCE_COLUMNS",
    "ADVANCE_COLUMN_NAMES",
    "ALL_FRONTS",
    "AREA_DECIMALS",
    "AREA_QUANTITIES",
    "DIRECT_NAME",
    "M2_PER_HA",
    "NO_FRONT",
    "AdvanceAreas",
    "AdvanceFigures",
    "AdvanceMoments",
    "AdvanceRow",
    "AdvanceTable",
    "AreaStates",
    "CapacityReport",
    "FillCapacity",
    "PeriodAreas",
    "PeriodCapacity",
    "PhaseAreas",
    "PhaseMoments",
    "PhaseWeights",
    "area_ha",
    "area_states",
    "area_steps",
    "area_text",
    "areas",
    "bench_slices",
    "capacity_report",
    "compare_moments",
    "cubicate",
    "cubicate_steps",
    "cumulate",
    "fill_capacities",
    "fill_capacity",
    "moment_groups",
    "moments",
    "moments_steps",
    "period_areas",
    "phase_area_m2",
    "phase_fronts",
    "phase_layer",
    "phase_weights",
    "phase_weights_steps",
    "temporary_paths",
    "waste_figures",
    "write_surface_steps",
]

_PATH = " ▸ "
_WEIGHT_SLACK = 1e-9
"""Lo que puede pasar de 1 la fracción de una celda por el redondeo de ``polygons.weights``."""


# --- La capacidad de una superficie declarada -------------------------------------------------------------------------------


def fill_capacity(surface: np.ndarray, start: np.ndarray, cell_m2: float, *, weights: np.ndarray | None = None) -> float:
    """La capacidad (m³) de la superficie declarada ``surface`` sobre la de partida ``start`` (de la misma rejilla, m, float64): ``Σ peso × máx(0, S − partida) × cell_m2`` en su huella, donde
    ``S`` y la partida tienen dato (``NaN`` o infinito: sin dato; lo que está por debajo de la partida no resta). ``weights`` (opcional, de la misma forma) es la fracción exacta de cada
    celda dentro de la huella (``polygons.weights``, de 0 a 1); sin él, cada celda con dato cuenta entera. Las entradas solo se leen. :class:`ValueError` (error del programa) si las formas
    difieren, ``cell_m2`` no es un número finito positivo o un peso no es un número finito de 0 a 1."""
    found = np.asarray(surface, dtype=np.float64)
    ground = np.asarray(start, dtype=np.float64)
    if found.ndim != 2 or found.shape != ground.shape:
        raise ValueError(f"la superficie declarada y la de partida son de la misma rejilla (2-D), no {found.shape} y {ground.shape}")
    area = _cell(cell_m2)
    weight = None
    if weights is not None:
        weight = np.asarray(weights, dtype=np.float64)
        if weight.shape != found.shape:
            raise ValueError(f"los pesos son de la forma de la rejilla {found.shape}, no {weight.shape}")
        if not np.isfinite(weight).all() or weight.min(initial=0.0) < 0.0 or weight.max(initial=0.0) > 1.0 + _WEIGHT_SLACK:
            raise ValueError("el peso de una celda es un número finito de 0 a 1")
    rows = np.flatnonzero(np.isfinite(found).any(axis=1))
    if rows.size == 0:
        return 0.0
    box = slice(int(rows[0]), int(rows[-1]) + 1)
    top, base = found[box], ground[box]
    with np.errstate(invalid="ignore"):
        rise = np.where(np.isfinite(top) & np.isfinite(base), top - base, 0.0)
    np.maximum(rise, 0.0, out=rise)
    if weight is not None:
        rise *= weight[box]
    return math.fsum(rise.sum(axis=1).tolist()) * area


def _cell(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(float(value)) or float(value) <= 0.0:
        raise ValueError(f"el área de una celda es un número finito positivo, no {value!r}")
    return float(value)


@dataclass(frozen=True, slots=True)
class FillCapacity:
    """La capacidad (``capacity_m3``) del relleno del hueco o de la escombrera ``fill`` (su código; ``name``, para una persona) de clase ``kind`` (``fill`` o ``dump``) declarado para
    el periodo ``period`` (su código). Un número finito ≥ 0; una clase desconocida o una capacidad que no es un número son errores del programa."""

    fill: str
    name: str
    kind: str
    period: str
    capacity_m3: float

    def __post_init__(self) -> None:
        for what, value in (("el código", self.fill), ("el nombre", self.name), ("el periodo", self.period)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{what} de una capacidad es un texto con contenido, no {value!r}")
        if self.kind not in FILL_KINDS:
            raise ValueError(f"la clase de una capacidad es una de {', '.join(FILL_KINDS)}, no {self.kind!r}")
        value = self.capacity_m3
        if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(float(value)) or float(value) < 0.0:
            raise ValueError(f"la capacidad de «{self.fill}» es un número finito ≥ 0, no {value!r}")
        object.__setattr__(self, "capacity_m3", float(value))


def fill_capacities(job: AdvanceJob) -> tuple[FillCapacity, ...]:
    """La capacidad de cada relleno y escombrera declarados del plan de ``job``, en el orden del plan: :func:`fill_capacity` de su superficie sobre la de partida, con el área de celda de la
    rejilla (cada celda con dato cuenta entera: las superficies son de la misma rejilla). Sin cambiar nada del trabajo."""
    if not isinstance(job, AdvanceJob):
        raise TypeError(f"las capacidades se leen de un AdvanceJob, no {job!r}")
    cell = job.grid.cell_area
    return tuple(FillCapacity(fill.code, fill.shown, fill.kind, fill.period, fill_capacity(job.fill_input(fill.code).surface, job.start, cell)) for fill in job.plan.fills)


# --- El informe -------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PeriodCapacity:
    """Las cifras de un periodo (``period``: su código; m³ salvo las relaciones): el estéril excavado en él (``waste_in_situ_m3``) y su volumen esponjado (``waste_swollen_m3``), los mismos
    **acumulados** hasta él (``cum_waste_in_situ_m3``, ``cum_waste_swollen_m3``), la capacidad de lo declarado para el periodo (``capacity_m3``, con la del relleno del hueco, ``fill_m3``, y la de la
    escombrera, ``dump_m3``; ``declared`` si hay algo declarado y ``fills`` lo declarado), el déficit ``máx(0, esponjado acumulado − capacidad)`` (``deficit_m3``), la holgura con signo
    ``capacidad − esponjado acumulado`` (``balance_m3``; negativa: falta) y las relaciones estéril/útil del periodo y acumuladas (:class:`~reserves.tonnage.Ratio`: m³/m³ in situ y t/t)."""

    period: str
    waste_in_situ_m3: float
    waste_swollen_m3: float
    cum_waste_in_situ_m3: float
    cum_waste_swollen_m3: float
    capacity_m3: float
    fill_m3: float
    dump_m3: float
    declared: bool
    fills: tuple[FillCapacity, ...]
    deficit_m3: float
    balance_m3: float
    ratio_m3: Ratio
    ratio_t: Ratio
    cum_ratio_m3: Ratio
    cum_ratio_t: Ratio


@dataclass(frozen=True, slots=True)
class CapacityReport:
    """El resultado de :func:`capacity_report`: las cifras de cada periodo (``periods``, en el orden de la entrada), los K que faltan (``missing``: el aviso de la 011, uno por unidad o
    componente estéril con volumen y sin K) y los avisos (``findings``: **hallazgos**, nunca errores; ``res.advance_capacity_deficit`` o ``res.advance_no_capacity``, por periodo)."""

    periods: tuple[PeriodCapacity, ...]
    missing: tuple[MissingParameter, ...] = ()
    findings: tuple[AdvanceFinding, ...] = ()

    def period(self, code: str) -> PeriodCapacity:
        """Las cifras del periodo ``code``; :class:`KeyError` si no está."""
        for item in self.periods:
            if item.period == code:
                return item
        raise KeyError(f"el informe no tiene el periodo «{code}»")


def capacity_report(waste_in_situ_by_unit: Mapping[str, Mapping[str, float]], column: MaterialColumn, params: Mapping[str, ResolvedParam | float | None],
                    fills: Iterable[FillCapacity], *, useful_in_situ_by_unit: Mapping[str, Mapping[str, float]] | None = None,
                    period_names: Mapping[str, str] | None = None) -> CapacityReport:
    """La capacidad, el estéril esponjado, el déficit y las relaciones de cada periodo (RF-022-20; A12).

    ``waste_in_situ_by_unit``: por código de periodo (**en el orden del plan**) y por código de unidad estéril de ``column``, los m³ excavados en ese periodo (los de la tabla de cifras
    por avance de la 011: un periodo sin estéril es ``{}``). ``params``: los valores de la 011 por clave (K de cada unidad, versión → proyecto; como ``tonnage``). ``fills``: la capacidad
    de lo declarado, de cada periodo (:func:`fill_capacities`). ``useful_in_situ_by_unit`` (opcional, la misma forma con las unidades útiles) da la relación estéril/útil; ``period_names``
    (opcional), el nombre de cada periodo para el texto del aviso (sin él, su código).

    Las entradas solo se leen. Errores del programa (:class:`ValueError`): una unidad que no es de la columna o con otro papel (un útil en el estéril, y al revés; una compuesta vale en
    los dos), un volumen negativo o no finito, un relleno de un periodo que no hay o repetido, y lo que rechaza ``tonnage`` (``res.percent_sum``, un K no válido)."""
    periods = list(waste_in_situ_by_unit)
    if len(set(periods)) != len(periods):
        raise ValueError("un periodo aparece una sola vez")
    useful = {code: dict(value) for code, value in (useful_in_situ_by_unit or {}).items()}
    unknown = [code for code in useful if code not in set(periods)]
    if unknown:
        raise ValueError(f"el útil nombra periodos que el estéril no tiene: {', '.join(unknown)}")
    declared = _group_fills(fills, periods)
    names = dict(period_names or {})
    waste = {code: _volumes(code, waste_in_situ_by_unit[code], column, Role.WASTE) for code in periods}
    useful = {code: _volumes(code, useful.get(code, {}), column, Role.USEFUL) for code in periods}
    order = {unit: number for number, unit in enumerate(column.codes)}
    items: list[PeriodCapacity] = []
    findings: list[AdvanceFinding] = []
    missing: dict[tuple[str, str | None, str], MissingParameter] = {}
    total: dict[str, list[float]] = {}
    cum_in_situ: list[float] = []
    cum_swollen: list[float] = []
    for code in periods:
        merged = _merge(waste[code], useful[code], order)
        result = tonnage(_rows(merged), column, params)
        in_situ, swollen = waste_figures(result.rows, column, missing)
        cum_in_situ.append(in_situ)
        cum_swollen.append(swollen)
        for unit, value in merged.items():
            total.setdefault(unit, []).append(value)
        every = {unit: math.fsum(values) for unit, values in total.items()}
        cumulative = tonnage(_rows(dict(sorted(every.items(), key=lambda pair: order[pair[0]]))), column, params)
        here = declared.get(code, ())
        capacity = math.fsum(entry.capacity_m3 for entry in here)
        swollen_so_far = math.fsum(cum_swollen)
        deficit = max(0.0, swollen_so_far - capacity)
        item = PeriodCapacity(
            code, in_situ, swollen, math.fsum(cum_in_situ), swollen_so_far, capacity,
            math.fsum(entry.capacity_m3 for entry in here if entry.kind == "fill"), math.fsum(entry.capacity_m3 for entry in here if entry.kind == "dump"),
            bool(here), tuple(here), deficit, capacity - swollen_so_far,
            *_ratios(result), *_ratios(cumulative))
        items.append(item)
        finding = _finding(item, names.get(code, code))
        if finding is not None:
            findings.append(finding)
    return CapacityReport(tuple(items), tuple(missing.values()), tuple(findings))


def _group_fills(fills: Iterable[FillCapacity], periods: Sequence[str]) -> dict[str, tuple[FillCapacity, ...]]:
    found: dict[str, list[FillCapacity]] = {}
    seen: set[str] = set()
    for entry in fills:
        if not isinstance(entry, FillCapacity):
            raise TypeError(f"una capacidad es una FillCapacity, no {entry!r}")
        if entry.fill in seen:
            raise ValueError(f"el relleno «{entry.fill}» aparece más de una vez")
        seen.add(entry.fill)
        if entry.period not in periods:
            raise ValueError(f"el relleno «{entry.fill}» es del periodo «{entry.period}», que el estéril no tiene")
        found.setdefault(entry.period, []).append(entry)
    return {code: tuple(values) for code, values in found.items()}


def _volumes(period: str, volumes: Mapping[str, float], column: MaterialColumn, role: Role) -> dict[str, float]:
    """Los m³ de las unidades de ``volumes`` (de ``period``), comprobados: de la columna, con el papel ``role`` (o compuestas), números finitos ≥ 0."""
    found: dict[str, float] = {}
    for code, value in volumes.items():
        if code not in column.codes:
            raise ValueError(f"«{code}» no es una unidad de la columna de materiales (periodo «{period}»)")
        unit = column.unit(code)
        if unit.role is not None and unit.role != role:
            raise ValueError(f"«{code}» es {'útil' if unit.role == Role.USEFUL else 'estéril'}: no va en {'el estéril' if role == Role.WASTE else 'el útil'} (periodo «{period}»)")
        if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(float(value)) or float(value) < 0.0:
            raise ValueError(f"el volumen de «{code}» en «{period}» es un número finito ≥ 0, no {value!r}")
        found[code] = float(value)
    return found


def _merge(waste: Mapping[str, float], useful: Mapping[str, float], order: Mapping[str, int]) -> dict[str, float]:
    """Los volúmenes del estéril y del útil juntos (una unidad en los dos suma), en el orden de la columna."""
    found: dict[str, float] = {}
    for code in sorted({*waste, *useful}, key=lambda unit: order[unit]):
        found[code] = math.fsum((waste.get(code, 0.0), useful.get(code, 0.0)))
    return found


def _rows(volumes: Mapping[str, float]) -> list[UnitVolume]:
    return [UnitVolume(ALL_DOMAINS, None, code, value) for code, value in volumes.items()]


def _shown(column: MaterialColumn, row: TonnageRow) -> str:
    unit = column.unit(row.unit)
    if row.component is None:
        return unit.shown
    for component in unit.components:
        if component.code == row.component:
            return unit.shown + _PATH + component.shown
    return unit.shown


def waste_figures(rows: Sequence[TonnageRow], column: MaterialColumn, missing: dict[tuple[str, str | None, str], MissingParameter]) -> tuple[float, float]:
    """(Pública desde la T25: ``advance_tonnage`` la usa con el mismo criterio para el estéril × K de cada fase y banco.) El estéril in situ y esponjado (m³) de las filas de ``rows`` (lo que pesa por sí mismo, de papel estéril): el esponjado de la 011 (in situ × K; lo suelto ya lo está); sin K, el
    volumen sin esponjar y el aviso en ``missing``; lo suelto sin K no tiene in situ."""
    in_situ: list[float] = []
    swollen: list[float] = []
    for row in rows:
        if row.role != Role.WASTE:
            continue
        if row.in_situ_m3 is not None:
            in_situ.append(row.in_situ_m3)
        if row.state == State.IN_SITU and row.swell_m3 is not None:
            swollen.append(row.swell_m3)
        else:
            swollen.append(row.volume_m3)
        if NO_SWELL in row.notes:
            key = swell_key(row.unit, row.component)
            missing.setdefault((row.unit, row.component, key), MissingParameter(row.unit, row.component, key, _shown(column, row)))
    return math.fsum(in_situ), math.fsum(swollen)


def _ratios(result: TonnageResult) -> tuple[Ratio, Ratio]:
    """Las relaciones estéril/útil (m³/m³ y t/t) de todo lo pesado en ``result``; sin filas, «sin material útil»."""
    if not result.groups:
        return Ratio(None, (NO_USEFUL,)), Ratio(None, (NO_USEFUL,))
    total = result.total
    return total.ratio_m3, total.ratio_t


def _shown_volume(value: float) -> Fixed:
    """Un volumen (m³) de un aviso con el formato del volumen (UI-07, T53: un decimal; ``reserves.plan_format``): el valor no se redondea, lo escribe el texto en el idioma pedido."""
    return Fixed(value, 1)


def _finding(item: PeriodCapacity, shown: str) -> AdvanceFinding | None:
    """El aviso del periodo: el déficit de un periodo declarado (``res.advance_capacity_deficit``) o el estéril de uno sin nada declarado (``res.advance_no_capacity``); ninguno si el
    esponjado acumulado cabe (o no hay estéril)."""
    if item.cum_waste_swollen_m3 <= item.capacity_m3 or item.cum_waste_swollen_m3 <= 0.0:
        return None
    if not item.declared:
        return AdvanceFinding("res.advance_no_capacity", item.period, volume_m3=item.deficit_m3, values={"period": shown, "value": _shown_volume(item.cum_waste_swollen_m3)})
    return AdvanceFinding("res.advance_capacity_deficit", item.period, volume_m3=item.deficit_m3,
                          values={"period": shown, "waste": _shown_volume(item.cum_waste_swollen_m3), "capacity": _shown_volume(item.capacity_m3), "value": _shown_volume(item.deficit_m3)})


# --- Cubicar cada avance con la 011 (T22; RF-022-22; A11) ----------------------------------------------------------------------


NO_FRONT = "—"
"""El frente de una fase que ningún frente del plan excava y el de «Fuera de los dominios» (P-11)."""
ALL_FRONTS = "*"
"""El frente de las filas del total (todos los dominios)."""
ADVANCE_COLUMNS: tuple[Column, ...] = (Column("advance", "TEXT", "Avance"), Column("front", "TEXT", "Frente"), *COLUMNS)
"""Las columnas de la tabla de los avances (``res_adv_``): ``advance`` y ``front`` y las nueve de la 011, que no cambian (P-11)."""
ADVANCE_COLUMN_NAMES: tuple[str, ...] = tuple(column.name for column in ADVANCE_COLUMNS)
ADDITIVE = ("cut_m3", "fill_m3", "net_m3", "volume_m3")
"""Los datos de la 011 que se suman de un avance al siguiente (el acumulado): lo demás (áreas, cota media, relaciones) no es aditivo."""

_EXCAVATION = "excavation"
_PHASE = "advance_figures"


@dataclass(frozen=True, slots=True)
class AdvanceRow:
    """Una fila de la tabla de los avances (``res_adv_``; P-11): el ``advance`` (código del periodo; en un acumulado, el del periodo hasta el que suma), el ``front`` (código del frente de la fase,
    :data:`NO_FRONT` o :data:`ALL_FRONTS`) y la fila de la 011 tal cual (:class:`~reserves.table.Row`, sin ninguna dimensión nueva)."""

    advance: str
    front: str
    row: Row

    def __post_init__(self) -> None:
        for what, value in (("el avance", self.advance), ("el frente", self.front)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{what} de una fila es un texto con contenido, no {value!r}")
        if not isinstance(self.row, Row):
            raise TypeError(f"la fila de un avance es una Row de la 011, no {self.row!r}")

    def values(self) -> tuple[object, ...]:
        """Los valores en el orden de :data:`ADVANCE_COLUMN_NAMES`."""
        return (self.advance, self.front, *self.row.values())

    @classmethod
    def from_values(cls, values: Sequence[object]) -> AdvanceRow:
        """La fila de unos valores en el orden de :data:`ADVANCE_COLUMN_NAMES`."""
        return cls(str(values[0]), str(values[1]), Row.from_values(values[2:]))


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceTable:
    """Las cifras de un avance (``advance``: el código del periodo) o su acumulado (``cumulative``): sus ``rows`` (la tabla de volúmenes de la 011 con avance y frente: m³ in situ, **sin toneladas ni K**,
    P-12), los ``warnings`` (de la 011: ``res.same_surface``) y el ``volume`` de la 011 de donde salen (``None`` en un acumulado), con su núcleo y sus cifras con ámbito. Las toneladas y el esponjado
    de estas mismas filas, :func:`~reserves.advance_tonnage.advance_tonnage`."""

    advance: str
    rows: tuple[AdvanceRow, ...]
    volume: VolumeResult | None = None
    warnings: tuple[Notice, ...] = ()
    cumulative: bool = False

    def total(self, quantity: str) -> float:
        """El dato ``quantity`` del total (todos los dominios, todos los bancos, todas las unidades); :class:`KeyError` si la tabla no lo tiene o no tiene valor."""
        for entry in self.rows:
            row = entry.row
            if row.quantity == quantity and row.domain == ALL_DOMAINS and row.bench is None and row.unit is None and row.component is None and row.value is not None:
                return row.value
        raise KeyError(f"la tabla del avance «{self.advance}» no tiene el total «{quantity}»")

    def by_phase(self, quantity: str) -> dict[str, float]:
        """El dato ``quantity`` de cada fase (``""``: «Fuera de los dominios»), sin repartir por banco ni por unidad, en el orden de la tabla."""
        return {entry.row.domain: entry.row.value for entry in self._split(quantity) if entry.row.value is not None}

    def by_front(self, quantity: str) -> dict[str, float]:
        """El dato ``quantity`` de cada frente (:data:`NO_FRONT`: las fases sin frente y «Fuera de los dominios»): la suma de las de sus fases (``math.fsum``); todos suman el total."""
        found: dict[str, list[float]] = {}
        for entry in self._split(quantity):
            if entry.row.value is not None:
                found.setdefault(entry.front, []).append(entry.row.value)
        return {front: math.fsum(values) for front, values in found.items()}

    def _split(self, quantity: str) -> list[AdvanceRow]:
        return [entry for entry in self.rows if entry.row.quantity == quantity and entry.row.domain != ALL_DOMAINS and entry.row.bench is None
                and entry.row.unit is None and entry.row.component is None]


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceFigures:
    """Las cifras de un plan (:func:`cubicate`): la tabla de cada periodo (``tables``, en el orden del plan), las excavaciones escritas en sus temporales (``grids``: ``AdvanceGrid`` de papel
    ``excavation``, con su hash; de quien recibe el resultado), el frente de cada fase (``fronts``: nombre de la fase → código del frente), lo que hace falta para sumar (``column``, la
    del trabajo: **ningún parámetro**, ni densidad ni K, P-12) y las rodajas con que se cubicó (``slices``; T24 cubica la directa con las mismas)."""

    plan: str
    tables: tuple[AdvanceTable, ...]
    grids: tuple[AdvanceGrid, ...] = ()
    fronts: Mapping[str, str] = dataclasses.field(default_factory=dict)
    column: MaterialColumn | None = None
    slices: Slices | None = None

    def table(self, period: str) -> AdvanceTable:
        """La tabla del periodo ``period`` (su código); :class:`KeyError` si no está."""
        for item in self.tables:
            if item.advance == period:
                return item
        raise KeyError(f"el plan «{self.plan}» no tiene la tabla del avance «{period}»")

    def cumulative(self, period: str) -> AdvanceTable:
        """El acumulado hasta el periodo ``period`` (incluido): la suma (``math.fsum``) de lo aditivo (:data:`ADDITIVE`: desmonte, terraplén, neto y m³ por unidad, por fase, banco y unidad) de las
        tablas de los avances (:func:`cumulate`). Con el último periodo es la cubicación directa de la partida a la última excavación (ADR-0034); :class:`KeyError` si el periodo no está. Sus toneladas,
        :func:`~reserves.advance_tonnage.advance_tonnage`."""
        last = [item.advance for item in self.tables].index(self.table(period).advance)
        return AdvanceTable(period, cumulate([item.rows for item in self.tables[:last + 1]], period), None, (), True)


def cumulate(tables: Iterable[Sequence[AdvanceRow]], advance: str) -> tuple[AdvanceRow, ...]:
    """La suma de lo aditivo (:data:`ADDITIVE`: desmonte, terraplén, neto y m³ por unidad, por fase, banco y unidad) de las filas de ``tables`` (las de cada periodo, en orden) como filas del avance
    ``advance`` (``math.fsum``; el orden y el frente, los de la primera aparición; sin nota). Lo que no es aditivo (áreas, cota media, relaciones) no se acumula. Las entradas solo se leen."""
    sums: dict[tuple[object, ...], list[float]] = {}
    shown: dict[tuple[object, ...], AdvanceRow] = {}
    for rows in tables:
        for entry in rows:
            row = entry.row
            if row.quantity in ADDITIVE and row.value is not None:
                key = (row.domain, row.bench_z0, row.bench_z1, row.unit, row.component, row.quantity)
                sums.setdefault(key, []).append(row.value)
                shown.setdefault(key, entry)
    return tuple(AdvanceRow(advance, shown[key].front, dataclasses.replace(shown[key].row, value=math.fsum(values), note=None)) for key, values in sums.items())


def _front_label(domain: str, fronts: Mapping[str, str]) -> str:
    if domain == ALL_DOMAINS:
        return ALL_FRONTS
    if domain == OUTSIDE_DOMAINS:
        return NO_FRONT
    return fronts.get(domain, NO_FRONT)


def phase_fronts(plan: Plan) -> dict[str, str]:
    """El frente de cada fase del plan (nombre de la fase → código del frente), en el orden del plan (P-11). Una fase en más de un frente es ``res.advance_domains_overlap`` con la fase y los dos
    frentes (como :meth:`~reserves.plan_model.Plan.validate`, H-8): la fase pertenece a lo sumo a un frente. Una fase que ningún frente excava no está en el mapa."""
    if not isinstance(plan, Plan):
        raise TypeError(f"los frentes de las fases son los de un Plan, no {plan!r}")
    found: dict[str, str] = {}
    shown = {front.code: front.shown for front in plan.fronts}
    for front in plan.fronts:
        for phase in front.domain:
            if phase in found and found[phase] != front.code:
                raise ResError("res.advance_domains_overlap", obj=f"Plan «{plan.shown}»", field=f"res.plan.{plan.code}.front.{front.code}", value=phase,
                               front=shown[found[phase]], other=front.shown)
            found[phase] = front.code
    return found


def phase_layer(job: AdvanceJob) -> DomainLayer | None:
    """Las fases del trabajo como la capa de dominios de la 011 (``DomainLayer``, campo ``fase``): un polígono por parte, con el nombre de su fase; ``None`` si el trabajo no tiene fases. Las que no
    cuentan para la producción (D-15) también son dominios: sus cifras salen aparte, no se pierden."""
    if not isinstance(job, AdvanceJob):
        raise TypeError(f"las fases son las de un AdvanceJob, no {job!r}")
    parts: list[Polygon] = []
    for phase in job.phases:
        for polygon in phase.polygons:
            parts.append(Polygon(len(parts) + 1, phase.name, tuple(polygon.rings)))
    return DomainLayer("fases", "fase", tuple(parts)) if parts else None


def bench_slices(job: AdvanceJob) -> Slices:
    """Las rodajas de la cubicación de un avance: la altura y el ancla del perfil de los frentes (``BenchSpec``; la 013). Un solo cálculo por avance usa un solo reparto: con perfiles de otra altura
    o de otra ancla (módulo la altura) es un error del programa (:class:`ValueError`; quien llama da ``slices`` a :func:`cubicate_steps`) y un trabajo sin frentes no tiene perfil."""
    if not isinstance(job, AdvanceJob):
        raise TypeError(f"las rodajas son las de un AdvanceJob, no {job!r}")
    profiles = [item.profile for item in job.fronts]
    if not profiles:
        raise ValueError("el trabajo no tiene frentes: sin perfil no hay altura ni ancla de banco; da las rodajas explícitas")
    first = profiles[0]
    for other in profiles[1:]:
        shift = (other.anchor_m - first.anchor_m) / first.height_m
        if other.height_m != first.height_m or abs(shift - round(shift)) > 1e-9:
            raise ValueError(f"los perfiles «{first.code}» y «{other.code}» no comparten la altura y el ancla de banco ({first.height_m} m / {first.anchor_m} m y {other.height_m} m / "
                             f"{other.anchor_m} m): da las rodajas explícitas")
    return Slices(first.height_m, first.anchor_m, None)


GridPaths = Callable[[str, str], tuple[Path, Path]]
"""Dónde se escribe una superficie: ``(papel, periodo) → (destino final, temporal)`` (``periodo`` vacío en las de la partida y las bases)."""


def temporary_paths(directory: Path | str, *, stem: str = "adv") -> GridPaths:
    """Los sitios de las superficies de un plan en ``directory``: ``<stem>_<papel>[_<periodo>].tif`` como destino y su ``.tmp`` como temporal (``gis.geotiff.writer.temporary_path``). T31 da en su
    lugar los del ``ResultWriter``. No crea nada."""
    folder = Path(directory)

    def paths(role: str, period: str = "") -> tuple[Path, Path]:
        final = folder / ((f"{stem}_{role}_{period}" if period else f"{stem}_{role}") + ".tif")
        return final, writer.temporary_path(final)

    return paths


def write_surface_steps(raster: Raster, final: Path | str, temporary: Path | str) -> Generator[None, None, ContentDigest]:
    """Escribe ``raster`` entero en su temporal ``temporary`` (el perfil ``project``: Float64, los mismos bits, ``NaN`` sin dato; ``final`` es el destino al que lo pondrá quien confirma, no se
    toca) **por teselas, un paso cada una**, y calcula su hash de contenido por bandas (un paso cada una); devuelve el :class:`~core.content.encoder.ContentDigest`, el que da ``gis.geotiff@1`` al
    leer el fichero. Cerrar el generador a mitad o un fallo borran el temporal. ``raster`` no se modifica. Lo que no se puede escribir se rechaza al avanzar (``GisError``)."""
    final, temporary = Path(final), Path(temporary)
    steps = writer.write_steps(raster, final, profile="project", temporary=temporary, replace=False)
    with closing(steps):  # cerrar o fallar a mitad borra el temporal
        while True:
            try:
                next(steps)
            except StopIteration:
                break
            yield
    try:
        yield
        hasher = ContentHasher("raster", declarations=DATASET_DECLARATIONS, reader=GEOTIFF.id, normalizer=NORMALIZER)
        feed = hasher.begin_grid(raster_header(raster))
        values = raster.values
        band = max(1, DIGEST_BLOCK_CELLS // max(1, values.shape[1]))
        for top in range(0, values.shape[0], band):
            feed.update(values[top:top + band])
            yield
        feed.finish()
        return hasher.digest()
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _unlink(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _full(job: AdvanceJob, calibration: PlanCalibration, index: int) -> np.ndarray:
    """La excavación del periodo ``index`` en **toda** la rejilla del proyecto: la de la calibración en su ventana y ``NaN`` fuera (así el kernel de la 011 deja fuera lo que no se excava)."""
    found = np.full(job.grid.shape, np.nan)
    assert calibration.window is not None
    rows, cols = calibration.window
    found[rows, cols] = calibration.excavations[index]
    return found


def _fixed_roles(job: AdvanceJob) -> dict[str, np.ndarray | None]:
    """Las superficies de la columna que lee la 011 (papel → array de la rejilla), de las bases y espesores del trabajo; :class:`ValueError` si falta alguna."""
    found: dict[str, np.ndarray | None] = {}
    for unit in () if job.column is None else job.column.units:
        for role, wanted, arrays in ((base_role(unit.code), unit.base, job.bases), (thickness_role(unit.code), unit.thickness, job.thicknesses)):
            if wanted is None:
                continue
            if unit.code not in arrays:
                found[role] = None  # lo dice cubicate_steps si tampoco se da en las fuentes
                continue
            found[role] = arrays[unit.code]
    return found


def cubicate_steps(job: AdvanceJob, calibration: PlanCalibration, *, crs: CrsRef, vertical: VerticalRef, grid_paths: GridPaths,
                   sources: Mapping[str, SurfaceSource] | None = None, slices: Slices | None = None, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de cubicar cada avance del plan de ``job`` con su ``calibration`` (véase el módulo; RF-022-22, A11), de ``budget_s`` como mucho cada uno y cancelables; el último lleva el
    :class:`AdvanceFigures` en ``result``. ``crs`` y ``vertical`` son los del proyecto (los de las superficies escritas); ``grid_paths``, dónde se escribe cada una (:func:`temporary_paths`).
    ``sources`` (opcional) da, por papel (``volumes.START``, ``volumes.base_role(unidad)``, ``volumes.thickness_role(unidad)``), las superficies que ya son ficheros del proyecto y que son **las
    mismas** que lee el trabajo: no se escribe otra copia ni se borran. ``slices`` sustituye a las del perfil (:func:`bench_slices`).

    Rechaza **al llamar**, sin escribir nada: ``res.advance_domains_overlap`` (una fase en más de un frente, P-11); :class:`TypeError` y :class:`ValueError` (errores del programa) si el trabajo o la
    calibración no son de este plan, si falta una superficie de la columna o si los perfiles no comparten rodajas y no se dan. Al avanzar, los rechazos de la 011 (``ResError``: superficies de otra
    rejilla, dominios no válidos…) y los del disco (``GisError``): en cualquier caso se borran todos los temporales."""
    if not isinstance(job, AdvanceJob):
        raise TypeError(f"se cubica un AdvanceJob, no {job!r}")
    if not isinstance(calibration, PlanCalibration):
        raise TypeError(f"la calibración es una PlanCalibration, no {calibration!r}")
    plan = job.plan
    if calibration.plan != plan.code:
        raise ValueError(f"la calibración es del plan «{calibration.plan}», no del «{plan.code}»")
    if calibration.window is not None and len(calibration.excavations) != len(plan.periods):
        raise ValueError(f"la calibración da {len(calibration.excavations)} excavaciones y el plan tiene {len(plan.periods)} periodos")
    fronts = phase_fronts(plan)
    given = dict(sources or {})
    for role, source in given.items():
        if not isinstance(source, SurfaceSource):
            raise TypeError(f"la superficie «{role}» es una SurfaceSource, no {source!r}")
    arrays = _fixed_roles(job)
    for role, values in arrays.items():
        if values is None and role not in given:
            raise ValueError(f"el trabajo no trae la superficie «{role}» de la columna de materiales ni se da en las fuentes")
    chosen = bench_slices(job) if slices is None and calibration.window is not None else slices
    budget = step_budget(budget_s)
    return _progress(_work(job, calibration, crs, vertical, grid_paths, given, arrays, chosen, fronts, budget), budget, len(plan.periods), "Avances cubicados")


def cubicate(job: AdvanceJob, calibration: PlanCalibration, *, crs: CrsRef, vertical: VerticalRef, grid_paths: GridPaths,
             sources: Mapping[str, SurfaceSource] | None = None, slices: Slices | None = None) -> AdvanceFigures:
    """:func:`cubicate_steps` de una vez: el :class:`AdvanceFigures`. Mismos rechazos."""
    last: Progress | None = None
    for last in cubicate_steps(job, calibration, crs=crs, vertical=vertical, grid_paths=grid_paths, sources=sources, slices=slices):
        pass
    if last is None or not isinstance(last.result, AdvanceFigures):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("la cubicación de los avances no dio resultado")
    return last.result


def _progress[T](work: Generator[str, None, T], budget_s: float, periods: int, finished: str, phase: str = _PHASE) -> Iterator[Progress]:
    """Las unidades de ``work`` (cada ``yield``, un mensaje) en pasos de ``budget_s`` como mucho; el último (``finished``) lleva el valor de retorno de ``work``."""
    steps = paced(work, budget_s)
    done = 0
    try:
        while True:
            try:
                message = next(steps)
            except StopIteration as stop:
                result = stop.value
                break
            done += 1
            yield Progress(phase, done, max(done + 1, periods), message)
    finally:
        steps.close()
    yield Progress(phase, done + 1, done + 1, finished, result=result)


def _source(path: Path, name: str, crs: CrsRef, vertical: VerticalRef) -> SurfaceSource:
    return grid_source(path, name=name, crs=crs, vertical=vertical)


def _work(job: AdvanceJob, calibration: PlanCalibration, crs: CrsRef, vertical: VerticalRef, grid_paths: GridPaths, given: Mapping[str, SurfaceSource],
          arrays: Mapping[str, np.ndarray | None], slices: Slices | None, fronts: Mapping[str, str], budget_s: float) -> Generator[str, None, AdvanceFigures]:
    plan = job.plan
    scratch: list[Path] = []  # lo que se borra siempre: la partida y las bases escritas aquí
    kept: list[Path] = []  # las excavaciones: de quien recibe el resultado si termina
    finished = False
    try:
        if calibration.window is None:  # ningún frente tiene qué excavar: nada que cubicar
            finished = True
            return AdvanceFigures(plan.code, (), (), dict(fronts), job.column, slices)
        layer = phase_layer(job)
        fixed = yield from _fixed_sources(job, arrays, given, grid_paths, crs, vertical, scratch)
        before = fixed[START]
        before_ref = SurfaceRef(dataset=f"{plan.code}_{START}", label=before.name)
        tables: list[AdvanceTable] = []
        grids: list[AdvanceGrid] = []
        columns = {role: source for role, source in fixed.items() if role != START}
        for index, period in enumerate(plan.periods):
            final, temporary = grid_paths(_EXCAVATION, period.code)
            kept.append(temporary)
            writing = write_surface_steps(Raster(job.grid, _full(job, calibration, index), crs, vertical), final, temporary)
            digest = yield from _says(f"Escribiendo la excavación del periodo «{period.shown}»…", writing)
            grids.append(AdvanceGrid(period.code, _EXCAVATION, temporary, digest))
            after = _source(temporary, f"Excavación del periodo «{period.shown}»", crs, vertical)
            after_ref = SurfaceRef(dataset=f"{plan.code}_{_EXCAVATION}_{period.code}", label=after.name)
            request = VolumeRequest(f"{plan.code}_{period.code}", before_ref, after_ref, domains=layer, slices=slices, column=job.column, min_thickness_m=job.min_thickness_m,
                                    presence_m=job.presence_m, point_scale=job.point_scale)
            volume = yield from _volume(request, {START: before, FINAL: after, **columns}, budget_s)
            tables.append(_table(period.code, volume, fronts))
            before, before_ref = after, after_ref
        finished = True
        return AdvanceFigures(plan.code, tuple(tables), tuple(grids), dict(fronts), job.column, slices)
    finally:
        for path in scratch if finished else (*scratch, *kept):
            _unlink(path)


def _fixed_sources(job: AdvanceJob, arrays: Mapping[str, np.ndarray | None], given: Mapping[str, SurfaceSource], grid_paths: GridPaths, crs: CrsRef, vertical: VerticalRef,
                   scratch: list[Path]) -> Generator[str, None, dict[str, SurfaceSource]]:
    """Las superficies fijas de la 011 (la partida y las bases) como fuentes: las de ``given`` tal cual y las demás escritas por teselas en un temporal de ``grid_paths`` (que se anota en
    ``scratch``: lo borra quien llama, siempre). Comparten la cubicación de cada avance (T22) y la directa de los momentos (T24)."""
    fixed: dict[str, SurfaceSource] = {}
    for role, values in ((START, job.start), *arrays.items()):
        if role in given:
            fixed[role] = given[role]
            continue
        final, temporary = grid_paths(role, "")
        scratch.append(temporary)
        yield from _says(f"Escribiendo la superficie «{role}» para cubicar los avances…", write_surface_steps(Raster(job.grid, np.asarray(values), crs, vertical), final, temporary))
        fixed[role] = _source(temporary, f"{job.plan.shown}: {role}", crs, vertical)
    return fixed


def _says[T](message: str, work: Generator[None, None, T]) -> Generator[str, None, T]:
    """Las unidades de ``work`` (que no dicen nada) con su ``message``; devuelve lo que devuelve ``work`` y cerrarlo lo cierra."""
    with closing(work):
        while True:
            try:
                next(work)
            except StopIteration as stop:
                return stop.value  # type: ignore[no-any-return]
            yield message


def _volume(request: VolumeRequest, sources: Mapping[str, SurfaceSource], budget_s: float) -> Generator[str, None, VolumeResult]:
    """Una cubicación de la 011 entre dos superficies, paso a paso (cerrar el generador la cierra)."""
    steps = volume_steps(request, sources, budget_s=budget_s)
    with closing(steps):
        for progress in steps:
            if progress.result is not None:
                result = progress.result
                assert isinstance(result, VolumeResult)
                return result
            yield progress.message
    raise RuntimeError("la cubicación no dio resultado")  # inalcanzable: el último paso lo lleva


def _table(period: str, volume: VolumeResult, fronts: Mapping[str, str]) -> AdvanceTable:
    """La tabla de un avance: las filas de la 011 con avance y frente (volúmenes in situ: ni toneladas ni K, P-12)."""
    rows = tuple(AdvanceRow(period, _front_label(item.domain, fronts), item) for item in volume.rows)
    return AdvanceTable(period, rows, volume, tuple(volume.warnings))


# --- Las superficies «a dos estados» por fase y avance (T23; RF-022-23) ---------------------------------------------------------


M2_PER_HA = 10_000.0
"""Los m² de una hectárea."""
AREA_QUANTITIES: Mapping[str, Quantity] = MappingProxyType({item.name: item for item in (
    Quantity("affected_m2", "m2", "res.affected_m2", "Area affected and not restored"),
    Quantity("restored_m2", "m2", "res.restored_m2", "Area restored"),
    Quantity("unaffected_m2", "m2", "res.unaffected_m2", "Area not affected"),
    Quantity("phase_area_m2", "m2", None, "Area of the phase"),
)})
"""Los datos de las filas del cuadro «a dos estados» (:class:`AdvanceRow` con la fila de la 011 de ese dato): las tres áreas, con la clave de su cifra, y la superficie de la fase (la de su
geometría: solo fila de la tabla; la cifra de la partición es ``res.phase_area_m2``)."""
AREA_DECIMALS: Mapping[str, int] = MappingProxyType({"m2": 0, "ha": 2})
"""Con cuántos decimales se lee un área en la presentación: los m² como las demás tablas de la 011 (0) y las hectáreas con dos («19,35 ha»); el valor guardado no se redondea."""
_AREA_SLACK = 1e-9
"""Lo que pueden pasar de la superficie de una fase las áreas medidas con pesos (el redondeo de las fracciones): hasta ahí, lo no afectado es 0; más es un error del programa."""
_AREA_PHASE = "advance_areas"


def area_ha(area_m2: float) -> float:
    """El área ``area_m2`` (m²) en hectáreas (``/ 10.000``): la misma cifra que se enseña en m² (la presentación no tiene otra)."""
    return float(area_m2) / M2_PER_HA


def area_text(area_m2: float, unit: str = "m2") -> str:
    """El área ``area_m2`` (m²) como se lee en la presentación (sin la unidad), en ``unit`` (``m2``: sin decimales; ``ha``: dos, con la coma decimal del idioma de Geoblender; :data:`AREA_DECIMALS`).
    :class:`ValueError` con otra unidad o un valor que no es un número finito."""
    decimals = AREA_DECIMALS.get(unit)
    if decimals is None:
        raise ValueError(f"«{unit}» no es una unidad de las áreas del cuadro: {', '.join(AREA_DECIMALS)}")
    value = _finite(area_m2, "el área")
    return format_number(area_ha(value) if unit == "ha" else value, decimals)


def _finite(value: object, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(float(value)):
        raise ValueError(f"{what} es un número finito, no {value!r}")
    return float(value)


def phase_area_m2(polygons: Sequence[Polygon]) -> float:
    """La superficie (m²) de una fase **de su geometría** (la cifra única de la partición, ADR-0034; nunca la suma de celdas): la de cada polígono (``polygons``: el primer anillo, el exterior, menos
    sus huecos, en cualquier sentido), con el área de cada anillo respecto a su primer vértice (no se pierde precisión con coordenadas absolutas de UTM) y la suma exacta (``math.fsum``). Con los
    anillos orientados como los da la partición (exterior antihorario, huecos horarios) es bit a bit la de ``phases_vector.phase_metrics``."""
    parts: list[float] = []
    for polygon in polygons:
        for number, ring in enumerate(polygon.rings):
            area = abs(signed_area(np.asarray(ring, dtype=np.float64)))
            parts.append(area if number == 0 else -area)
    return math.fsum(parts)


@dataclass(frozen=True, slots=True, eq=False)
class PhaseWeights:
    """Los **pesos exactos** de las fases en la rejilla (``polygons.weights``: la fracción de cada celda que cae dentro del polígono de cada fase) de un trabajo: sus ``names`` (en el orden del trabajo), su
    superficie de la geometría (``areas_m2``, :func:`phase_area_m2`) y lo que suman sus pesos (``covered_m2``: la de la geometría si cabe en la rejilla; menos si se sale), y las entradas de las
    celdas con peso (``rows``, ``cols``: de la rejilla; ``domain``: la posición de la fase en ``names``; ``weight``: de 0 a 1; solo lectura, ordenadas por banda y fase), para pesar con ellas cualquier
    máscara de celdas. Una celda de borde da una entrada por cada fase que la toca."""

    grid: Grid
    names: tuple[str, ...]
    areas_m2: tuple[float, ...]
    covered_m2: tuple[float, ...]
    rows: np.ndarray
    cols: np.ndarray
    domain: np.ndarray
    weight: np.ndarray


def _row_range(job: AdvanceJob) -> tuple[int, int]:
    """Las filas de la rejilla que pueden tocar las fases (su caja en y, con una fila de margen): ``(primera, última + 1)``, vacío si ninguna."""
    grid = job.grid
    north = [float(ring[:, 1].max()) for phase in job.phases for polygon in phase.polygons for ring in polygon.rings]
    south = [float(ring[:, 1].min()) for phase in job.phases for polygon in phase.polygons for ring in polygon.rings]
    if not north:
        return 0, 0
    first = min(grid.nrows, max(0, math.floor((grid.north - max(north)) / grid.dy) - 1))
    last = min(grid.nrows, max(0, math.ceil((grid.north - min(south)) / grid.dy) + 1))
    return first, max(first, last)


def _inside_grid(job: AdvanceJob, phase: Sequence[Polygon]) -> bool:
    extent = job.grid.extent
    for polygon in phase:
        for ring in polygon.rings:
            low, high = ring[:, :2].min(axis=0), ring[:, :2].max(axis=0)
            if low[0] < extent.xmin or low[1] < extent.ymin or high[0] > extent.xmax or high[1] > extent.ymax:
                return False
    return True


def _weights_work(job: AdvanceJob) -> Generator[str, None, PhaseWeights]:
    grid = job.grid
    names = tuple(item.name for item in job.phases)
    areas = tuple(phase_area_m2(item.polygons) for item in job.phases)
    layer = phase_layer(job)
    rows: list[np.ndarray] = []
    cols: list[np.ndarray] = []
    domain: list[np.ndarray] = []
    weight: list[np.ndarray] = []
    if layer is not None:
        edges = domain_edges(layer.polygons, grid)
        if tuple(item.value for item in edges) != names:  # inalcanzable: phase_layer da las fases en su orden
            raise RuntimeError("los dominios de las fases no están en el orden del trabajo")
        yield "Pesos de las fases…"
        first, last = _row_range(job)
        for top in range(first, last, BAND_ROWS):
            band = cell_weights([item.edges for item in edges], None, grid, slice(top, min(top + BAND_ROWS, last)))
            keep = band.domain < band.count  # «Fuera de los dominios» no es de ninguna fase
            rows.append(band.rows[keep].astype(np.int32))
            cols.append(band.cols[keep].astype(np.int32))
            domain.append(band.domain[keep].astype(np.int32))
            weight.append(band.weight[keep])
            yield "Pesos de las fases…"

    def joined(parts: list[np.ndarray], kind: type) -> np.ndarray:
        found = np.concatenate(parts) if parts else np.zeros(0, dtype=kind)
        found.flags.writeable = False
        return found

    found_domain = joined(domain, np.int32)
    found_weight = joined(weight, np.float64)
    covered = np.bincount(found_domain, weights=found_weight, minlength=len(names)) * grid.cell_area
    for number, item in enumerate(job.phases):
        if _inside_grid(job, item.polygons) and abs(float(covered[number]) - areas[number]) > _AREA_SLACK * max(areas[number], 1.0):
            raise ValueError(f"los pesos de la fase «{item.name}» suman {float(covered[number])!r} m² y su geometría, {areas[number]!r} m²: la fase no es un polígono válido de la rejilla "
                             "(¿anillos que se cruzan?)")
    return PhaseWeights(grid, names, areas, tuple(float(value) for value in covered), joined(rows, np.int32), joined(cols, np.int32), found_domain, found_weight)


def phase_weights_steps(job: AdvanceJob, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de calcular los pesos exactos de las fases de ``job`` (:class:`PhaseWeights`; el último lleva el resultado en ``result``), de ``budget_s`` como mucho cada uno, **una banda de filas por
    unidad** y cancelables (cerrar el generador no deja nada). Se calculan **una vez por plan**: no dependen del periodo. :class:`TypeError` (error del programa) si ``job`` no es un
    :class:`~reserves.plan_model.AdvanceJob`; :class:`ValueError` si los pesos de una fase que cabe en la rejilla no suman su geometría a ≤ 10⁻⁹."""
    if not isinstance(job, AdvanceJob):
        raise TypeError(f"los pesos de las fases son los de un AdvanceJob, no {job!r}")
    return _progress(_weights_work(job), step_budget(budget_s), 1, "Pesos de las fases calculados", _AREA_PHASE)


def phase_weights(job: AdvanceJob) -> PhaseWeights:
    """:func:`phase_weights_steps` de una vez: los :class:`PhaseWeights`. Mismos rechazos."""
    last: Progress | None = None
    for last in phase_weights_steps(job):
        pass
    if last is None or not isinstance(last.result, PhaseWeights):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("los pesos de las fases no dieron resultado")
    return last.result


@dataclass(frozen=True, slots=True, eq=False)
class AreaStates:
    """Los estados de las celdas de un avance (``period``: su código), como máscaras booleanas de la **rejilla entera** (solo lectura): ``affected`` las **afectadas sin restaurar** (excavadas, rellenadas o con
    escombrera, o de transición, y no restauradas) y ``restored`` las **restauradas** (llegan a la superficie restaurada, acumuladas). Una celda es de uno, del otro o de ninguno (no afectada)."""

    period: str
    affected: np.ndarray
    restored: np.ndarray


def area_states(job: AdvanceJob, calibration: PlanCalibration, index: int, item: PeriodMdt) -> AreaStates:
    """Los estados de las celdas del periodo ``index`` (RF-022-23): ``item`` es su MDT (:class:`~reserves.advance_compose.PeriodMdt`, **con su rejilla**: sin ``sink``) y ``calibration`` la del plan.

    - **Excavada**: ``E < partida − e`` con la excavación del periodo (la de la calibración, en su ventana) y el espesor mínimo ``e`` de la 011 (``job.min_thickness_m``); **rellenada o con escombrera**:
      ``MDT > partida + e``; lo uno o lo otro y **no restaurada** es **afectada** (también la rampa de transición de la T17, que aún no llega a la superficie restaurada).
    - **Restaurada**: las celdas que **llegan** a la superficie restaurada (``item.reached``, acumuladas: lo restaurado se mantiene); sin restauración progresiva, ninguna. Una celda restaurada no es afectada
      aunque su MDT quede por encima de la partida.

    Una celda sin dato de partida no tiene estado. Las entradas solo se leen. :class:`TypeError` o :class:`ValueError` (errores del programa) si algo no es de este plan, el periodo no existe o no es el
    de ``item``, o ``item`` ya no trae su MDT (lo recogió un ``sink``: calcule las áreas al recibirlo)."""
    if not isinstance(job, AdvanceJob):
        raise TypeError(f"las áreas son las de un AdvanceJob, no {job!r}")
    if not isinstance(calibration, PlanCalibration):
        raise TypeError(f"la calibración es una PlanCalibration, no {calibration!r}")
    if not isinstance(item, PeriodMdt):
        raise TypeError(f"el MDT de un periodo es un PeriodMdt, no {item!r}")
    plan = job.plan
    if calibration.plan != plan.code:
        raise ValueError(f"la calibración es del plan «{calibration.plan}», no del «{plan.code}»")
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(plan.periods):
        raise ValueError(f"el plan «{plan.code}» no tiene el periodo número {index!r}")
    if item.period != plan.periods[index].code:
        raise ValueError(f"el MDT es del periodo «{item.period}» y el periodo número {index} del plan es «{plan.periods[index].code}»")
    if item.mdt is None:
        raise ValueError(f"el MDT del periodo «{item.period}» no está en el resultado (lo recogió el sink): calcule las áreas al recibirlo")
    start = job.start
    e = job.min_thickness_m
    mdt = item.mdt
    with np.errstate(invalid="ignore"):
        affected = np.isfinite(mdt) & np.isfinite(start) & (mdt > start + e)  # rellenada o con escombrera
        if calibration.window is not None:
            rows, cols = calibration.window
            excavation = calibration.excavations[index]
            ground = start[rows, cols]
            affected[rows, cols] |= np.isfinite(excavation) & np.isfinite(ground) & (excavation < ground - e)  # excavada
    if item.reached is None:
        restored = np.zeros(start.shape, dtype=bool)
    else:
        restored = np.array(item.reached, dtype=bool)
        affected &= ~restored
    affected.flags.writeable = False
    restored.flags.writeable = False
    return AreaStates(item.period, affected, restored)


@dataclass(frozen=True, slots=True)
class PhaseAreas:
    """Las áreas «a dos estados» de una fase (``phase``: su nombre) en un avance (m²): la superficie de la fase (``phase_m2``, **la de su geometría**: la cifra única), la **afectada sin restaurar**
    (``affected_m2``), la **restaurada** (``restored_m2``) y la **no afectada** (``unaffected_m2``), que suman la superficie de la fase. ``*_ha``: las mismas cifras en hectáreas para la presentación.
    Valores finitos ≥ 0 (error del programa si no)."""

    phase: str
    phase_m2: float
    affected_m2: float
    restored_m2: float
    unaffected_m2: float

    def __post_init__(self) -> None:
        if not isinstance(self.phase, str) or not self.phase.strip():
            raise ValueError(f"el nombre de una fase es un texto con contenido, no {self.phase!r}")
        for name in ("phase_m2", "affected_m2", "restored_m2", "unaffected_m2"):
            value = _finite(getattr(self, name), f"«{name}» de la fase «{self.phase}»")
            if value < 0.0:
                raise ValueError(f"«{name}» de la fase «{self.phase}» es ≥ 0, no {value!r}")
            object.__setattr__(self, name, value)

    @property
    def phase_ha(self) -> float:
        return area_ha(self.phase_m2)

    @property
    def affected_ha(self) -> float:
        return area_ha(self.affected_m2)

    @property
    def restored_ha(self) -> float:
        return area_ha(self.restored_m2)

    @property
    def unaffected_ha(self) -> float:
        return area_ha(self.unaffected_m2)

    def value(self, quantity: str) -> float:
        """El dato ``quantity`` (de :data:`AREA_QUANTITIES`) en m²; :class:`KeyError` si no es de ese cuadro."""
        if quantity not in AREA_QUANTITIES:
            raise KeyError(f"«{quantity}» no es un dato del cuadro a dos estados")
        return float(getattr(self, "phase_m2" if quantity == "phase_area_m2" else quantity))


def _area_row(domain: str, quantity: str, value: float) -> Row:
    return Row(domain, None, None, None, None, quantity, value, AREA_QUANTITIES[quantity].unit)


@dataclass(frozen=True, slots=True)
class PeriodAreas:
    """Las áreas «a dos estados» de cada fase en un avance (``period``: su código), en el orden de las fases del trabajo."""

    period: str
    phases: tuple[PhaseAreas, ...]

    def phase(self, name: str) -> PhaseAreas:
        """Las áreas de la fase ``name``; :class:`KeyError` si no está."""
        for item in self.phases:
            if item.phase == name:
                return item
        raise KeyError(f"el avance «{self.period}» no tiene la fase «{name}»")

    def total(self, quantity: str) -> float:
        """El dato ``quantity`` de todas las fases juntas (``math.fsum``)."""
        return math.fsum(item.value(quantity) for item in self.phases)

    def rows(self, fronts: Mapping[str, str]) -> tuple[AdvanceRow, ...]:
        """Las áreas como filas con el envoltorio de los avances (:class:`AdvanceRow`): por fase (su nombre es el dominio) y por dato (:data:`AREA_QUANTITIES`), con el frente de la fase
        (``fronts``: :func:`phase_fronts`; :data:`NO_FRONT` la que no tiene), y al final el **total** de cada dato (dominio «*», frente :data:`ALL_FRONTS`: la suma de las fases)."""
        found = [AdvanceRow(self.period, fronts.get(item.phase, NO_FRONT), _area_row(item.phase, quantity, item.value(quantity))) for item in self.phases for quantity in AREA_QUANTITIES]
        found += [AdvanceRow(self.period, ALL_FRONTS, _area_row(ALL_DOMAINS, quantity, self.total(quantity))) for quantity in AREA_QUANTITIES]
        return tuple(found)

    def figures(self) -> tuple[FigureSpec, ...]:
        """Las tres áreas de cada fase como cifras CALCULADO (``FigureSpec``: ``res.affected_m2``, ``res.restored_m2`` y ``res.unaffected_m2``, unidad ``m2``) con ámbito de avance y fase
        (``{"advance": código, "phase": nombre}``); el mismo número que la fila de la tabla."""
        return tuple(FigureSpec(str(AREA_QUANTITIES[quantity].figure), item.value(quantity), "m2", scope={"advance": self.period, "phase": item.phase})
                     for item in self.phases for quantity in ("affected_m2", "restored_m2", "unaffected_m2"))


@dataclass(frozen=True, slots=True)
class AdvanceAreas:
    """Las áreas «a dos estados» de un plan (:func:`areas`): las de cada periodo en el orden del plan (``periods``) y el frente de cada fase (``fronts``, :func:`phase_fronts`) para sus filas."""

    plan: str
    periods: tuple[PeriodAreas, ...]
    fronts: Mapping[str, str] = dataclasses.field(default_factory=dict)

    def period(self, code: str) -> PeriodAreas:
        """Las áreas del periodo ``code``; :class:`KeyError` si no está."""
        for item in self.periods:
            if item.period == code:
                return item
        raise KeyError(f"el plan «{self.plan}» no tiene las áreas del avance «{code}»")

    def rows(self) -> tuple[AdvanceRow, ...]:
        """Las filas de todos los periodos, en su orden."""
        return tuple(entry for item in self.periods for entry in item.rows(self.fronts))

    def figures(self) -> tuple[FigureSpec, ...]:
        """Las cifras de todos los periodos, en su orden."""
        return tuple(spec for item in self.periods for spec in item.figures())


def _check_weights(job: AdvanceJob, weights: PhaseWeights) -> None:
    if not isinstance(weights, PhaseWeights):
        raise TypeError(f"los pesos son unos PhaseWeights, no {weights!r}")
    if weights.names != tuple(item.name for item in job.phases) or not weights.grid.same_geometry(job.grid):
        raise ValueError("los pesos no son los de las fases y la rejilla de este trabajo")


def period_areas(job: AdvanceJob, calibration: PlanCalibration, weights: PhaseWeights, index: int, item: PeriodMdt) -> PeriodAreas:
    """Las áreas «a dos estados» de cada fase en el periodo ``index`` (RF-022-23): los estados de sus celdas (:func:`area_states`) pesados con los de la fase (``weights``, de :func:`phase_weights`)
    y la no afectada como el resto de la geometría. Sirve para calcular cada periodo **al recibir su MDT** de un ``sink`` (``weights`` se calcula una sola vez). Mismos rechazos que
    :func:`area_states` y :class:`TypeError` o :class:`ValueError` si los pesos no son los del trabajo."""
    states = area_states(job, calibration, index, item)
    _check_weights(job, weights)
    cell = job.grid.cell_area
    count = len(weights.names)
    through = (weights.rows, weights.cols)
    affected = np.bincount(weights.domain, weights=weights.weight * states.affected[through], minlength=count) * cell
    restored = np.bincount(weights.domain, weights=weights.weight * states.restored[through], minlength=count) * cell
    found: list[PhaseAreas] = []
    for number, name in enumerate(weights.names):
        total, taken, back = weights.areas_m2[number], float(affected[number]), float(restored[number])
        rest = total - taken - back
        if rest < 0.0:
            if -rest > _AREA_SLACK * max(total, 1.0):
                raise ValueError(f"las áreas afectada ({taken!r} m²) y restaurada ({back!r} m²) de la fase «{name}» pasan de su geometría ({total!r} m²)")
            rest = 0.0
        found.append(PhaseAreas(name, total, taken, back, rest))
    return PeriodAreas(item.period, tuple(found))


def area_steps(job: AdvanceJob, calibration: PlanCalibration, mdt: PlanMdt, *, weights: PhaseWeights | None = None, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de calcular las áreas «a dos estados» de cada fase y avance del plan de ``job`` (RF-022-23; véase el módulo) con su ``calibration`` y los MDT de ``mdt``
    (:func:`~reserves.advance_compose.compose`, **con sus rejillas**: sin ``sink``), de ``budget_s`` como mucho cada uno y cancelables (cerrar el generador no deja nada: no se escribe nada); el último lleva
    el :class:`AdvanceAreas` en ``result``. ``weights`` (opcional) son los pesos ya calculados de las fases (:func:`phase_weights`); sin ellos, se calculan al principio.

    Rechaza **al llamar**: :class:`TypeError` o :class:`ValueError` (errores del programa) si lo que se da no es de este plan, los MDT no son uno por periodo o alguno ya no trae su rejilla."""
    if not isinstance(job, AdvanceJob):
        raise TypeError(f"las áreas son las de un AdvanceJob, no {job!r}")
    if not isinstance(calibration, PlanCalibration):
        raise TypeError(f"la calibración es una PlanCalibration, no {calibration!r}")
    if not isinstance(mdt, PlanMdt):
        raise TypeError(f"los MDT son un PlanMdt, no {mdt!r}")
    plan = job.plan
    if calibration.plan != plan.code or mdt.plan != plan.code:
        raise ValueError(f"la calibración y los MDT son de los planes «{calibration.plan}» y «{mdt.plan}», no del «{plan.code}»")
    if tuple(item.period for item in mdt.periods) != tuple(period.code for period in plan.periods):
        raise ValueError(f"los MDT son de los periodos {', '.join(item.period for item in mdt.periods)} y los del plan «{plan.code}», {', '.join(period.code for period in plan.periods)}")
    for item in mdt.periods:
        if item.mdt is None:
            raise ValueError(f"el MDT del periodo «{item.period}» no está en el resultado (lo recogió el sink): calcule las áreas al recibirlo con period_areas")
    if weights is not None:
        _check_weights(job, weights)
    return _progress(_areas_work(job, calibration, mdt, weights), step_budget(budget_s), len(plan.periods) + 1, "Áreas de los avances calculadas", _AREA_PHASE)


def _areas_work(job: AdvanceJob, calibration: PlanCalibration, mdt: PlanMdt, weights: PhaseWeights | None) -> Generator[str, None, AdvanceAreas]:
    if weights is None:
        weights = yield from _weights_work(job)
    found: list[PeriodAreas] = []
    for index, item in enumerate(mdt.periods):
        shown = job.plan.periods[index].shown
        yield f"Estados de las celdas del periodo «{shown}»…"
        found.append(period_areas(job, calibration, weights, index, item))
        yield f"Áreas del periodo «{shown}»…"
    return AdvanceAreas(job.plan.code, tuple(found), phase_fronts(job.plan))


def areas(job: AdvanceJob, calibration: PlanCalibration, mdt: PlanMdt, *, weights: PhaseWeights | None = None) -> AdvanceAreas:
    """:func:`area_steps` de una vez: el :class:`AdvanceAreas`. Mismos rechazos."""
    last: Progress | None = None
    for last in area_steps(job, calibration, mdt, weights=weights):
        pass
    if last is None or not isinstance(last.result, AdvanceAreas):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("las áreas de los avances no dieron resultado")
    return last.result


# --- Los momentos: Σ avances contra la cubicación directa de cada fase (T24; RF-022-24; A14) ------------------------------------

DIRECT_NAME = "Cubicación directa"
"""El nombre de la cubicación directa en las comparaciones (el de una fase lleva su nombre: «Cubicación directa de «A»»)."""
OUTSIDE_SHOWN = "Fuera de los dominios"
"""Cómo se llama, para una persona, lo que ninguna fase cubre (el dominio ``""`` de la 011)."""
_MOMENTS_PHASE = "advance_moments"
_MISMATCH = "res.stages_mismatch"


def moment_groups(periods: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Los momentos de una comparación: los códigos de ``periods`` (en el orden del plan) en grupos de periodos **consecutivos** de ``⌈n / MAX_STAGES⌉`` como mucho cada uno, de modo que ``stages`` (que
    admite hasta 10 momentos) los compare siempre: hasta 10 periodos, uno por momento; con más, el mismo tamaño de grupo para todos (el último, el resto). Sin periodos, sin momentos;
    :class:`ValueError` si un código se repite."""
    codes = tuple(periods)
    if len(set(codes)) != len(codes):
        raise ValueError(f"un periodo aparece una sola vez: {list(codes)}")
    if not codes:
        return ()
    size = -(-len(codes) // MAX_STAGES)
    return tuple(codes[first:first + size] for first in range(0, len(codes), size))


def _group_name(group: Sequence[str]) -> str:
    return group[0] if len(group) == 1 else f"{group[0]}–{group[-1]}"


def _tolerance_pct(value: object) -> float:
    """La tolerancia de los momentos (%), la de ``stages``: un número finito en (0; 100]."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"la tolerancia de los momentos es un número (%), no {value!r}")
    number = float(value)
    if not math.isfinite(number) or not 0.0 < number <= 100.0:
        raise ValueError(f"la tolerancia de los momentos está en (0; 100] %, no {value!r}")
    return number


def _moment_row(row: Row) -> bool:
    """Si ``row`` es de lo que compara ``stages``: el desmonte o el terraplén totales de un dominio, o el volumen de una unidad en él (sin banco ni componente)."""
    if row.value is None or row.bench is not None or row.component is not None:
        return False
    return (row.quantity in (CUT, FILL) and row.unit is None) or (row.quantity == UNIT_VOLUME and row.unit is not None)


def _moment_table(name: str, members: Sequence[AdvanceTable], domain: str, materials: str | None) -> StageTable:
    """La tabla de un momento (``members``: los avances que agrupa, en orden) en ``domain``: lo aditivo de cada uno sumado con ``math.fsum`` (un solo avance, tal cual) y presentado como las filas
    «*» de su tabla. Nada se ajusta; las filas de entrada no cambian."""
    values: dict[tuple[str, str | None], list[float]] = {}
    first: dict[tuple[str, str | None], Row] = {}
    for item in members:
        for entry in item.rows:
            row = entry.row
            if row.domain == domain and _moment_row(row):
                key = (row.quantity, row.unit)
                values.setdefault(key, []).append(float(row.value))  # type: ignore[arg-type]
                first.setdefault(key, row)
    return StageTable(name, tuple(dataclasses.replace(first[key], domain=ALL_DOMAINS, value=math.fsum(found), note=None) for key, found in values.items()), materials)


def _direct_table(name: str, rows: Sequence[Row], domain: str, materials: str | None) -> StageTable:
    """La tabla de la directa en ``domain``, presentada como sus filas «*» (la fila de la 011 con el dominio cambiado)."""
    found: dict[tuple[str, str | None], Row] = {}
    for row in rows:
        if row.domain == domain and _moment_row(row):
            found.setdefault((row.quantity, row.unit), dataclasses.replace(row, domain=ALL_DOMAINS, note=None))
    return StageTable(name, tuple(found.values()), materials)


@dataclass(frozen=True, slots=True, eq=False)
class PhaseMoments:
    """La comparación de los avances con la directa en **un reparto**: una fase (``phase``: su nombre; ``""`` lo que ninguna fase cubre) o el total (``*``). ``shown`` es su nombre para una persona;
    ``result``, el de ``stages.stages`` (comparaciones, filas de la tabla ``res_stg_``, cifras y avisos de la 011)."""

    phase: str
    shown: str
    result: StagesResult

    @property
    def cut(self) -> Comparison:
        """La comparación del desmonte total del reparto: la suma de los avances, la directa y su diferencia (m³ y %)."""
        return self.result.comparison(CUT)

    @property
    def fill(self) -> Comparison:
        """La comparación del terraplén total del reparto."""
        return self.result.comparison(FILL)


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceMoments:
    """Los momentos de un plan (:func:`compare_moments`): la tolerancia usada (``tolerance_pct``, %), los ``groups`` de periodos que forman cada momento (códigos, en orden: uno por periodo hasta
    10 y grupos consecutivos con más, :func:`moment_groups`), la comparación del ``total`` (``None`` si el plan no tiene avances que comparar), la de cada fase (``phases``: en el orden de la entrada y,
    si la directa tiene algo fuera de ellas, «Fuera de los dominios» al final) y los ``warnings`` (los de la 011, ``Notice``: ``res.stages_mismatch`` por cada comparación que pasa de la tolerancia, de
    cada fase y del total, y ``res.stages_materials_differ`` por cada momento con otra columna, una sola vez)."""

    plan: str
    tolerance_pct: float
    groups: tuple[tuple[str, ...], ...]
    total: PhaseMoments | None
    phases: tuple[PhaseMoments, ...]
    warnings: tuple[Notice, ...] = ()

    def phase(self, name: str) -> PhaseMoments:
        """La comparación de la fase ``name`` (``""``: lo que ninguna fase cubre); :class:`KeyError` si no está."""
        for item in self.phases:
            if item.phase == name:
                return item
        raise KeyError(f"los momentos del plan «{self.plan}» no tienen la fase «{name}»")

    def figures(self) -> tuple[FigureSpec, ...]:
        """Las cifras de las comparaciones (``res.stages_sum_m3``, ``res.stages_diff_m3`` y ``res.stages_diff_pct`` de ``stages``, CALCULADO, finitas): las del total tal cual y las de cada fase con
        el ámbito ``phase`` (su nombre) añadido al de ``stages`` (``stages`` = el plan, ``volume`` y, en una unidad, ``unit``)."""
        if self.total is None:
            return ()
        found = list(self.total.result.figures)
        for item in self.phases:
            found.extend(dataclasses.replace(spec, scope={**spec.scope, "phase": item.phase}) for spec in item.result.figures)
        return tuple(found)


def compare_moments(figures: AdvanceFigures, direct: Iterable[Row], *, tolerance_pct: float, phases: Sequence[str], materials: str | None = None, direct_materials: str | None = None,
                    unit_names: Mapping[str, str] | None = None) -> AdvanceMoments:
    """Compara la suma de los avances de ``figures`` con la cubicación directa ``direct`` (las filas de su tabla de la 011, :attr:`~reserves.volumes.VolumeResult.rows`: con las **mismas fases como
    dominios**, rodajas y columna que los avances) en el total y en cada fase de ``phases`` (nombres; la directa ha de tener sus filas; lo que no cubre ninguna, el dominio ``""``, se compara también
    si la directa lo tiene), con la tolerancia ``tolerance_pct`` (%). Es pura y no relee nada (D-33). ``materials`` y ``direct_materials`` son la «huella» de la columna de los avances y de la
    directa (``None``: sin columna; distintas, el aviso ``res.stages_materials_differ`` de la 011). ``unit_names`` (código → nombre) pone las unidades de los avisos. Las entradas solo se leen.

    Errores del programa (:class:`ValueError`, :class:`TypeError`): una tolerancia fuera de (0; 100] %, una fase repetida o ``*``, o una tabla sin el desmonte o el terraplén de un reparto."""
    if not isinstance(figures, AdvanceFigures):
        raise TypeError(f"los momentos son los de unas AdvanceFigures, no {figures!r}")
    tolerance = _tolerance_pct(tolerance_pct)
    rows = tuple(direct)
    for item in rows:
        if not isinstance(item, Row):
            raise TypeError(f"la directa se da como filas de la 011 (Row), no {item!r}")
    names = tuple(phases)
    if len(set(names)) != len(names) or ALL_DOMAINS in names:
        raise ValueError(f"las fases de los momentos son distintas y ninguna es «{ALL_DOMAINS}»: {list(names)}")
    if not figures.tables:  # ningún frente tiene qué excavar: nada que comparar
        return AdvanceMoments(figures.plan, tolerance, (), None, ())
    groups = moment_groups([item.advance for item in figures.tables])
    by_code = {item.advance: item for item in figures.tables}
    splits = [(ALL_DOMAINS, "")]
    splits += [(name, OUTSIDE_SHOWN if name == OUTSIDE_DOMAINS else name) for name in names]
    if OUTSIDE_DOMAINS not in names and any(item.domain == OUTSIDE_DOMAINS and _moment_row(item) for item in rows):
        splits.append((OUTSIDE_DOMAINS, OUTSIDE_SHOWN))
    found: list[PhaseMoments] = []
    warnings: list[Notice] = []
    for domain, label in splits:
        moments = [_moment_table(_group_name(group), [by_code[code] for code in group], domain, materials) for group in groups]
        wanted = DIRECT_NAME if domain == ALL_DOMAINS else f"{DIRECT_NAME} de «{label}»"
        result = stages(moments, _direct_table(wanted, rows, domain, direct_materials), name=figures.plan, tolerance_pct=tolerance, unit_names=unit_names)
        found.append(PhaseMoments(domain, label, result))
        # la columna de un momento es la misma en todos los repartos: el aviso de la 011 sale una vez, del total
        warnings.extend(item for item in result.warnings if domain == ALL_DOMAINS or item.code == _MISMATCH)
    return AdvanceMoments(figures.plan, tolerance, groups, found[0], tuple(found[1:]), tuple(warnings))


def _materials_token(column: MaterialColumn | None) -> str | None:
    """La «huella» de una columna de materiales para compararla con la de la directa: ``None`` sin columna; si no, el hash de su contenido (mismas unidades, mismos papeles y estados)."""
    if column is None:
        return None
    return hashlib.sha256(repr(column).encode("utf-8")).hexdigest()


def moments_steps(job: AdvanceJob, figures: AdvanceFigures, *, crs: CrsRef, vertical: VerticalRef, grid_paths: GridPaths, tolerance_pct: float,
                  sources: Mapping[str, SurfaceSource] | None = None, unit_names: Mapping[str, str] | None = None, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de comparar la suma de los avances de ``figures`` (:func:`cubicate`, del plan de ``job``) con la cubicación directa de cada fase (véase el módulo; RF-022-24, A14), de ``budget_s`` como
    mucho cada uno y cancelables; el último lleva el :class:`AdvanceMoments` en ``result``. La directa es **una** ``volume_steps`` de la 011 de la partida a la última excavación de ``figures``
    (``figures.grids[-1]``, que ha de seguir en su sitio) con las fases del trabajo como dominios, las rodajas con que se cubicó (``figures.slices``) y la columna del trabajo. ``crs`` y ``vertical``
    son los del proyecto; ``grid_paths``, dónde se escriben la partida y las bases si no se dan como ficheros del proyecto en ``sources`` (los mismos papeles que :func:`cubicate_steps`); se borran
    siempre. ``tolerance_pct`` es ``res.stages_tolerance_pct`` del proyecto (%, un número que se recibe).

    Rechaza **al llamar**, sin escribir nada: :class:`TypeError` y :class:`ValueError` (errores del programa) si el trabajo o las cifras no son de este plan, las excavaciones no son una por periodo o
    no están ya en su sitio, la columna no es la de los avances, falta una superficie de la columna o la tolerancia no está en (0; 100] %. Al avanzar, los rechazos de la 011 y los del disco; un
    fallo o cerrar a mitad borran todo lo escrito aquí (las excavaciones no se tocan)."""
    if not isinstance(job, AdvanceJob):
        raise TypeError(f"se compara un AdvanceJob, no {job!r}")
    if not isinstance(figures, AdvanceFigures):
        raise TypeError(f"los momentos son los de unas AdvanceFigures, no {figures!r}")
    plan = job.plan
    if figures.plan != plan.code:
        raise ValueError(f"las cifras son del plan «{figures.plan}», no del «{plan.code}»")
    tolerance = _tolerance_pct(tolerance_pct)
    if figures.tables:
        codes = tuple(item.advance for item in figures.tables)
        if codes != tuple(period.code for period in plan.periods):
            raise ValueError(f"las cifras son de los periodos {', '.join(codes)} y los del plan «{plan.code}», {', '.join(period.code for period in plan.periods)}")
        if tuple(item.period for item in figures.grids) != codes or any(item.role != _EXCAVATION for item in figures.grids):
            raise ValueError("las cifras no traen una excavación por periodo: sin la última no hay cubicación directa")
        if not figures.grids[-1].path.is_file():
            raise ValueError(f"la excavación del periodo «{codes[-1]}» ya no está en su sitio: la directa se cubica antes de ponerla en el proyecto")
        if figures.column != job.column:
            raise ValueError("la columna de materiales de los avances no es la del trabajo: la directa se cubica con la misma")
    given = dict(sources or {})
    for role, source in given.items():
        if not isinstance(source, SurfaceSource):
            raise TypeError(f"la superficie «{role}» es una SurfaceSource, no {source!r}")
    arrays = _fixed_roles(job)
    for role, values in arrays.items():
        if values is None and role not in given:
            raise ValueError(f"el trabajo no trae la superficie «{role}» de la columna de materiales ni se da en las fuentes")
    chosen = figures.slices if figures.slices is not None else (bench_slices(job) if figures.tables else None)
    names = dict(unit_names) if unit_names is not None else {unit.code: unit.shown for unit in (() if job.column is None else job.column.units)}
    budget = step_budget(budget_s)
    return _progress(_moments_work(job, figures, crs, vertical, grid_paths, given, arrays, chosen, tolerance, names, budget), budget, 3, "Momentos comparados", _MOMENTS_PHASE)


def moments(job: AdvanceJob, figures: AdvanceFigures, *, crs: CrsRef, vertical: VerticalRef, grid_paths: GridPaths, tolerance_pct: float,
            sources: Mapping[str, SurfaceSource] | None = None, unit_names: Mapping[str, str] | None = None) -> AdvanceMoments:
    """:func:`moments_steps` de una vez: el :class:`AdvanceMoments`. Mismos rechazos."""
    last: Progress | None = None
    for last in moments_steps(job, figures, crs=crs, vertical=vertical, grid_paths=grid_paths, tolerance_pct=tolerance_pct, sources=sources, unit_names=unit_names):
        pass
    if last is None or not isinstance(last.result, AdvanceMoments):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("la comparación de los momentos no dio resultado")
    return last.result


def _moments_work(job: AdvanceJob, figures: AdvanceFigures, crs: CrsRef, vertical: VerticalRef, grid_paths: GridPaths, given: Mapping[str, SurfaceSource],
                  arrays: Mapping[str, np.ndarray | None], slices: Slices | None, tolerance: float, unit_names: Mapping[str, str], budget_s: float) -> Generator[str, None, AdvanceMoments]:
    plan = job.plan
    if not figures.tables:  # nada que comparar y nada que escribir
        return AdvanceMoments(plan.code, tolerance, (), None, ())
    scratch: list[Path] = []  # la partida y las bases escritas aquí: se borran siempre
    try:
        fixed = yield from _fixed_sources(job, arrays, given, grid_paths, crs, vertical, scratch)
        before = fixed[START]
        last = figures.grids[-1]
        shown = plan.periods[-1].shown
        after = _source(last.path, f"Excavación del periodo «{shown}»", crs, vertical)
        request = VolumeRequest(f"{plan.code}_direct", SurfaceRef(dataset=f"{plan.code}_{START}", label=before.name), SurfaceRef(dataset=f"{plan.code}_{_EXCAVATION}_{last.period}", label=after.name),
                                domains=phase_layer(job), slices=slices, column=job.column, min_thickness_m=job.min_thickness_m, presence_m=job.presence_m, point_scale=job.point_scale)
        columns = {role: source for role, source in fixed.items() if role != START}
        volume = yield from _volume(request, {START: before, FINAL: after, **columns}, budget_s)
        yield "Comparando los avances con la cubicación directa…"
        token = _materials_token(job.column)
        return compare_moments(figures, volume.rows, tolerance_pct=tolerance, phases=tuple(item.name for item in job.phases), materials=token, direct_materials=token, unit_names=unit_names)
    finally:
        for path in scratch:
            _unlink(path)
