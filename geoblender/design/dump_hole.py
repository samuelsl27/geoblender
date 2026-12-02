# SPDX-License-Identifier: GPL-3.0-or-later
"""La capacidad de un relleno de hueco por periodo (spec 031, T11; HU-031-3; RF-031-18; plan 031 §5.4 A7, H-7 y H-19).

Un relleno de hueco se rellena a medida que el hueco se excava: en cada periodo ``p`` solo cuenta lo que **ya está excavado hasta él** (RF-031-18). Para cada periodo con su apoyo ``z_p`` (la
excavación de ``p``, **completada con el terreno fuera de su ventana**: lo da la preparación en ``DumpJob.hole_supports``) se repiten A1 a A3 de la escombrera exterior con **la ventana del perímetro del
hueco** (``design.dump_domain.dump_cells``, ``design.dump_surface``):

- **No se rellena donde la excavación sigue.** Las celdas cuya excavación continúa después de ``p`` (``z_p − z_final > e``, con ``z_final`` el apoyo del **último** periodo declarado y ``e`` el espesor
  mínimo de la 012, ``res.verify.min_thickness_m``, que da quien llama; estricto: lo que queda por excavar ``≤ e`` no cuenta) se tratan como **restringidas**: no entran en ``M`` y son semillas del pie **a la
  cota de su apoyo** (:func:`restricted_cells`, :func:`hole_cells`). Lo que la 012 prohíbe rellenar (intocables, zonas «sin relleno») también sigue sin rellenarse (``allowed_cells``).
- **La capacidad del periodo** es la última de su curva (:func:`~design.dump_model.capacity_of`), **al final del periodo** (la excavación del periodo ya está hecha: H-7, la lectura más favorable,
  revisable). La coronación máxima ``max_crown_m`` es **obligatoria** en un hueco (H-9: sin ella el relleno crece por encima del borde): su ausencia es un error del programa que la preparación rechaza antes
  (``des.dump_crown_missing``).
- **Antes de excavar, capacidad 0.** Un periodo sin ninguna celda libre (toda la excavación «sigue») o sin volumen a la coronación máxima no tiene envolvente y su curva es **un solo punto de volumen 0** con su
  periodo, a la cota máxima: ``capacity_of(curva, periodo)`` no falla con otros periodos que sí traen puntos (hallazgo 3 de la T07).

**«Capacidad no decreciente» no vale en general** (hallazgo 2 de la T01): con las celdas cuya excavación sigue como semillas a la cota de su apoyo, un hueco cuya mitad pendiente se hace más honda **baja** la
capacidad de ese periodo (la envolvente de lo más hondo deja menos relleno pegado). Valen: 0 antes de excavar, el prisma entero al acabar y que dentro de **un** periodo la curva no decrece.

El cálculo da **solo curvas** (:class:`HoleCapacity`: una :class:`HolePeriod` por periodo): las envolventes **no se retienen** (una por periodo en toda la ventana serían decenas de megabytes cada una);
quien necesite la superficie de un periodo (el estado por periodo, T23: A4 sobre su curva) pide su envolvente con :func:`hole_envelope_steps`. La excavación **no depende de lo que se declare rellenado**
(H-19): el ciclo con la 022 no cambia su contenido.

Solo arrays y números (nivel 8, Python puro con numpy): nada del proyecto. Por pasos de ``STEP_BUDGET_S`` como mucho (``pace_progress``, cancelables), reutilizando las unidades de la envolvente y de la curva
de ``design.dump_surface``. Todo en float64 sobre las cotas absolutas del apoyo; ninguna entrada se modifica y cada llamada da arrays nuevos. **Perezoso** (RNF-001-03): habilitar Geoblender no lo importa.
"""

from __future__ import annotations

from collections.abc import Generator, Iterator
from dataclasses import dataclass

import numpy as np

from ..core.project.model import Progress
from ..gis.masks.compile import STEP_BUDGET_S
from .dump_domain import DumpCells, allowed_cells, dump_cells
from .dump_model import CapacityPoint, DumpJob, PeriodSurface, capacity_of
from .dump_surface import DumpEnvelope, _capacity_units, _check, _envelope_units
from .model import Metric
from .seeds import pace_progress

__all__ = [
    "HoleCapacity",
    "HolePeriod",
    "compute_hole",
    "compute_hole_curves",
    "compute_hole_envelope",
    "hole_cells",
    "hole_curves_steps",
    "hole_envelope_steps",
    "hole_steps",
    "restricted_cells",
]


@dataclass(frozen=True, slots=True, eq=False)
class HolePeriod:
    """La capacidad de un relleno de hueco en un periodo (A7): su ``period`` (código) y ``name``, su ``curve`` (:class:`~design.dump_model.CapacityPoint` con ese periodo, al menos uno: **un solo punto de
    volumen 0** antes de excavar) y las celdas cuya excavación **sigue** después de él (``restricted_cells``, ``restricted_area_m2``: no se rellenan). **CALCULADO**."""

    period: str
    name: str
    curve: tuple[CapacityPoint, ...]
    restricted_cells: int
    restricted_area_m2: float

    @property
    def capacity_m3(self) -> float:
        """La capacidad del periodo (m³): el volumen del último punto de su curva, **al final del periodo** (H-7); 0 antes de excavar."""
        return capacity_of(self.curve, self.period)


@dataclass(frozen=True, slots=True, eq=False)
class HoleCapacity:
    """Lo que da el cálculo de un relleno de hueco: una :class:`HolePeriod` por periodo, en el orden de los apoyos (``periods``). :attr:`curve` es la tupla de todos los puntos, por periodo y en su orden
    (la que :func:`~design.dump_model.capacity_of` y el balance leen por periodo)."""

    periods: tuple[HolePeriod, ...]

    @property
    def curve(self) -> tuple[CapacityPoint, ...]:
        """Todos los puntos de la curva por periodo, en el orden de los periodos."""
        return tuple(point for item in self.periods for point in item.curve)


# --- Las celdas de un periodo --------------------------------------------------------------------------------------------------


def _hole(job: object) -> DumpJob:
    """El trabajo de un relleno de hueco con su cota máxima (errores del programa, que la preparación rechaza antes: ``TypeError``, ``ValueError``)."""
    if not isinstance(job, DumpJob):
        raise TypeError(f"el relleno de un hueco sale de un DumpJob, no de {job!r}")
    if not job.spec.is_hole:
        raise ValueError(f"el destino «{job.spec.code}» no es un relleno de hueco (es «{job.spec.kind}»): no tiene capacidad por periodo")
    if job.spec.max_crown_m is None:
        raise ValueError(f"el relleno de hueco «{job.spec.code}» no tiene cota máxima (H-9: la rechaza antes la preparación, «des.dump_crown_missing»)")
    return job


def _restricted(support: PeriodSurface, final: PeriodSurface, min_thickness_m: float) -> np.ndarray:
    """Las celdas de la rejilla entera cuya excavación sigue después de ``support``: ``z_p − z_final > e`` (estricto; sin dato, no)."""
    with np.errstate(invalid="ignore"):
        return np.asarray((support.surface - final.surface) > min_thickness_m)


def restricted_cells(job: DumpJob, period: str) -> np.ndarray:
    """Las celdas de la **rejilla entera** donde la excavación **sigue** después del periodo ``period`` (``z_p − z_final > e``, con ``z_final`` la del último periodo declarado y ``e`` el espesor mínimo del
    trabajo): no se rellenan (RF-031-18). Una máscara booleana nueva; :class:`KeyError` si el destino no tiene apoyo en ``period``."""
    found = _hole(job)
    return _restricted(found.hole_support(period), found.hole_supports[-1], found.min_thickness_m)


def hole_cells(job: DumpJob, period: str) -> DumpCells:
    """**A1 del periodo** (RF-031-18): las celdas del hueco en ``period``, en la ventana de su perímetro: ``M`` sin las celdas cuya excavación sigue ni lo que la 012 prohíbe rellenar, y las semillas del pie
    (todo lo demás con dato, también las celdas que siguen, **a la cota del apoyo del periodo**: :meth:`~design.dump_domain.DumpCells.seed_levels` con ``job.hole_support(period).surface``)."""
    found = _hole(job)
    support = found.hole_support(period)
    allowed = allowed_cells(found) & ~_restricted(support, found.hole_supports[-1], found.min_thickness_m)
    return dump_cells(found.perimeters, found.grid, spill_m=found.spec.spill_m, fill_allowed=allowed, data=np.isfinite(support.surface))


def _envelope_of(job: DumpJob, support: PeriodSurface, cells: DumpCells) -> Generator[None, None, DumpEnvelope | None]:
    """Las unidades de la envolvente de un periodo: ``None`` sin celdas libres (antes de excavar)."""
    if not cells.fill.any():
        return None
    way = Metric(job.spec.metric)
    _check(cells, support.surface, job.profile, way)
    return (yield from _envelope_units(cells, support.surface, job.profile, way, f"{job.spec.name} (destino, periodo {support.name or support.period})"))


def _zero_point(job: DumpJob, period: str) -> CapacityPoint:
    """El punto único de un periodo sin nada que rellenar: volumen, área y altura 0, a la cota máxima."""
    assert job.spec.max_crown_m is not None
    return CapacityPoint(job.spec.max_crown_m, 0.0, 0.0, 0.0, 0, period)


# --- La envolvente de un periodo ---------------------------------------------------------------------------------------------


def hole_envelope_steps(job: DumpJob, period: str, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """**A2 del periodo** (RF-031-18): la envolvente :class:`~design.dump_surface.DumpEnvelope` del hueco en ``period`` (la de :func:`~design.dump_surface.envelope_steps` sobre :func:`hole_cells` y el apoyo
    del periodo), o ``None`` si el periodo no tiene celdas libres (antes de excavar). Por pasos de ``budget_s`` como mucho: el último ``Progress`` (fase «hole») lleva el resultado en ``result``. Es lo
    que pide el estado por periodo (T23). Un trabajo que no es de un relleno de hueco con su cota máxima o un periodo sin apoyo son errores del programa."""
    found = _hole(job)
    support = found.hole_support(period)
    cells = hole_cells(found, period)
    return pace_progress(_envelope_of(found, support, cells), budget_s, phase="hole", running="Calculando la envolvente del hueco…", finished="Envolvente del hueco calculada")


def compute_hole_envelope(job: DumpJob, period: str) -> DumpEnvelope | None:
    """:func:`hole_envelope_steps` de una vez (sin ceder el hilo): para las pruebas y para quien compone otros pasos con el suyo."""
    last: Progress | None = None
    for last in hole_envelope_steps(job, period):
        pass
    assert last is not None
    return last.result if isinstance(last.result, DumpEnvelope) else None


# --- A7: la capacidad por periodo ----------------------------------------------------------------------------------------------


def _hole_units(job: DumpJob) -> Generator[None, None, HoleCapacity]:
    """Las unidades de :func:`hole_steps`: por periodo, las celdas, la envolvente y la curva de capacidad (o el punto 0 antes de excavar)."""
    assert job.spec.max_crown_m is not None
    final = job.hole_supports[-1]
    allowed = allowed_cells(job)
    cell_area = float(job.grid.cell_area)
    yield None
    periods: list[HolePeriod] = []
    for support in job.hole_supports:
        restricted = _restricted(support, final, job.min_thickness_m)
        cells = dump_cells(job.perimeters, job.grid, spill_m=job.spec.spill_m, fill_allowed=allowed & ~restricted, data=np.isfinite(support.surface))
        yield None
        envelope = yield from _envelope_of(job, support, cells)
        curve: tuple[CapacityPoint, ...] = ()
        if envelope is not None:
            curve = yield from _capacity_units(envelope, job.spec.max_crown_m, job.min_thickness_m, support.period)
        del envelope
        if not curve:
            curve = (_zero_point(job, support.period),)
        count = int(np.count_nonzero(restricted[cells.window] & cells.reach))
        periods.append(HolePeriod(support.period, support.name, curve, count, count * cell_area))
        yield None
    return HoleCapacity(tuple(periods))


def hole_steps(job: DumpJob, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """**A7** (RF-031-18, H-7): la capacidad por periodo del relleno de hueco ``job`` (:class:`~design.dump_model.DumpJob` con ``hole_supports``, la excavación de cada periodo completada con el terreno) como
    un :class:`HoleCapacity`, por pasos de ``budget_s`` como mucho: el último ``Progress`` (fase «hole») lo lleva en ``result``. Para cada periodo, A1 a A3 con la ventana del perímetro del hueco y el apoyo
    del periodo, **sin rellenar donde la excavación sigue** y con la coronación máxima ``spec.max_crown_m`` (obligatoria); su capacidad es la última de su curva, al final del periodo; antes de excavar,
    0. Cuesta una envolvente por periodo (con la euclídea exacta ≈ 1 s en 12 ha). Cerrar el generador a mitad no deja nada; las entradas no se modifican. Un trabajo que no es un ``DumpJob`` de un relleno
    de hueco o sin cota máxima son errores del programa (``TypeError``, ``ValueError``): la preparación rechaza antes, con su capa, su destino, su campo y su valor."""
    found = _hole(job)
    return pace_progress(_hole_units(found), budget_s, phase="hole", running="Calculando la capacidad del hueco por periodo…", finished="Capacidad del hueco por periodo calculada")


def compute_hole(job: DumpJob) -> HoleCapacity:
    """:func:`hole_steps` de una vez (sin ceder el hilo): para las pruebas y para quien compone otros pasos con el suyo."""
    last: Progress | None = None
    for last in hole_steps(job):
        pass
    assert last is not None and isinstance(last.result, HoleCapacity)
    return last.result


def hole_curves_steps(job: DumpJob, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """:func:`hole_steps` con la curva plana por resultado: la tupla de todos los puntos (:class:`~design.dump_model.CapacityPoint`), por periodo y en su orden (plan 031 §5.4: ``hole_curves_steps``),
    que es la que leen ``capacity_of(curva, periodo)`` y el balance."""
    for step in hole_steps(job, budget_s=budget_s):
        if isinstance(step.result, HoleCapacity):
            yield Progress(step.phase, step.done, step.total, step.message, result=step.result.curve)
        else:
            yield step


def compute_hole_curves(job: DumpJob) -> tuple[CapacityPoint, ...]:
    """:func:`hole_curves_steps` de una vez (sin ceder el hilo)."""
    last: Progress | None = None
    for last in hole_curves_steps(job):
        pass
    assert last is not None and isinstance(last.result, tuple)
    return last.result

