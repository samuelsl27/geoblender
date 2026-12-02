# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que dibuja la vista previa del plan en la Vista 3D (spec 022, T38; HU-022-4; RF-022-18, RF-022-19, RF-022-29; plan 022 §5.5; UI-12, UI-31; ADR-0034).

La función de dominio **pura** que arma, para ``bl.draw.plan``, lo que se ve antes de crear nada: puntos, líneas y rótulos en coordenadas **absolutas** float64 (el dibujo las pasa a locales respecto al
GeoOrigin antes del float32, ADR-0005). **No escribe nada** en el proyecto **ni calcula nada de minería**: lo que dibuja lo dejaron la preparación (:func:`~reserves.advance_store.prepare_advances`,
:func:`~reserves.phases_store.prepare_phases`) y «Calcular»; aquí solo se reordena para el dibujo.

- **Las fases** (:func:`phases_preview`): el contorno del **recinto** y **cada marca** (polígono, línea o punto; o cada fase de la capa dibujada al reparar o comprobar) con su nombre y su orden de
  prioridad —su **color es el de su orden**: menor orden, primer color—; y, tras «Calcular», **el contorno de cada fase resultante** (con el color de su marca y su área) y **los hallazgos** (una
  astilla, lo que no es de ninguna fase, un hueco, un solape…) **en su lugar**.
- **Los avances** (:func:`advances_preview`, :func:`advances_preview_steps`): de cada frente, **la línea o el punto de arranque**, **la flecha del azimut de avance** (por azimut; desde el medio de la
  línea de arranque, **hacia donde avanza la excavación**, medido desde el norte y en sentido horario; un frente por distancia no la tiene) y **el contorno de su dominio**; y, tras «Calcular», **el
  contorno de cada avance por frente y periodo** (:func:`reserves.advance_layer.contour_row`: los mismos que escribe «Crear» en ``res_pad_``), con **el orden de su periodo** —su color— y **su fecha de
  fin** —su rótulo, UI-31: el color nunca es la única señal—, y **los hallazgos** con su lugar. Un cálculo rechazado no da contornos y trae su causa. Los contornos se sacan **de uno en uno** (un
  paso por frente y periodo) para que quien los dibuja ceda el hilo (RF-022-29).

**La caja** (:func:`extent`; T62, M-2): la de todo lo que dibuja la vista previa, en absolutas, para que la Vista 3D se acerque a ello al activarla: con la vista previa abierta desde un diálogo modal la persona no
puede acercar la vista y no sabía dónde estaba.

Los datos (:class:`PreviewFront`, :class:`PreviewContour`, :class:`PreviewPeriod`, :class:`PreviewShape`, :class:`PreviewFinding`, :class:`AdvancesPreview`, :class:`PhasesPreview`) son de solo lectura y
sus arrays, float64 de solo lectura. El texto de cada hallazgo sale ya en el idioma pedido. Este módulo es **perezoso** (lo importa ``bl.draw.plan`` al usarlo). Python puro con numpy (nivel 9).
"""

from __future__ import annotations

import datetime
import math
from collections.abc import Generator, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from . import advance_layer
from .plan_model import AdvanceJob, Front, FrontInput
from .plan_names import partition_fallback

__all__ = [
    "ARROW_FRACTION",
    "AdvancesPreview",
    "PhasesPreview",
    "PreviewContour",
    "PreviewFinding",
    "PreviewFront",
    "PreviewPeriod",
    "PreviewShape",
    "advances_preview",
    "advances_preview_steps",
    "extent",
    "phases_preview",
]

ARROW_FRACTION = 0.25
"""El largo de la flecha del azimut de avance: esta fracción del lado mayor de la caja del dominio del frente (de dibujo, no un dato minero)."""
MIN_ARROW_M = 1.0
"""El largo mínimo de la flecha (m): un dominio sin extensión no la deja en nada."""


# --- Los datos de lo que se dibuja -----------------------------------------------------------------------------------------------------


def _frozen(points: Any, width: int = 2) -> np.ndarray:
    """``points`` como array float64 ``(k, width)`` de solo lectura (copia)."""
    found = np.array(points, dtype=np.float64).reshape(-1, width)
    found.flags.writeable = False
    return found


def _open(ring: Any) -> np.ndarray:
    """Un anillo ``(k, 2)`` abierto (sin repetir el primer vértice al final), float64 de solo lectura."""
    points = np.asarray(ring, dtype=np.float64)[:, :2]
    if len(points) > 3 and bool(np.array_equal(points[0], points[-1])):
        points = points[:-1]
    return _frozen(points)


def _area(ring: np.ndarray) -> float:
    """El área con signo de un anillo (la lazada)."""
    x, y = ring[:, 0], ring[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


@dataclass(frozen=True, slots=True, eq=False)
class PreviewFront:
    """Un frente: su ``code`` y su ``name`` (el de la persona), su ``rank`` (su lugar en el plan), su ``mode`` (``azimuth`` o ``distance``), su ``azimuth_deg`` (hacia donde **avanza** la excavación, desde
    el norte, en sentido horario; ``None`` por distancia), su ``start`` (``(k, 2)``: un punto o una línea), de dónde sale la flecha (``arrow_from``, el medio de la línea de arranque por su longitud; ``None``
    sin azimut) y su largo (``arrow_length_m``), los anillos de su ``domain`` (los de sus fases), los nombres de sus ``phases`` y dónde va el rótulo del dominio (``anchor``)."""

    code: str
    name: str
    rank: int
    mode: str | None
    azimuth_deg: float | None
    start: np.ndarray
    arrow_from: tuple[float, float] | None
    arrow_length_m: float
    domain: tuple[np.ndarray, ...]
    phases: tuple[str, ...]
    anchor: tuple[float, float] | None

    @property
    def arrow_tip(self) -> tuple[float, float] | None:
        """La punta de la flecha: ``arrow_length_m`` m desde ``arrow_from`` en la dirección del azimut (desde el norte, horario: el este es 90°); ``None`` si no tiene flecha."""
        if self.arrow_from is None or self.azimuth_deg is None:
            return None
        angle = math.radians(self.azimuth_deg)
        return (self.arrow_from[0] + self.arrow_length_m * math.sin(angle), self.arrow_from[1] + self.arrow_length_m * math.cos(angle))

    @property
    def start_is_point(self) -> bool:
        """Si el arranque es un punto (una sola coordenada)."""
        return len(self.start) == 1


@dataclass(frozen=True, slots=True, eq=False)
class PreviewContour:
    """El contorno de un frente en un periodo: su ``front`` y su ``period`` (códigos) y sus nombres, el ``rank`` del periodo (su color), las fechas de inicio y de fin, los ``years``, la posición del frente
    (m), lo alcanzado y el objetivo (en la ``magnitud``: ``t`` o ``m3``), la diferencia (%), si está ``fixed`` a mano, sus ``rings`` (todos los anillos, abiertos) y el ``anchor`` donde va su rótulo (un
    vértice de su borde)."""

    front: str
    front_name: str
    period: str
    period_name: str
    rank: int
    start_date: datetime.date
    end_date: datetime.date
    years: float
    position_m: float
    reached: float
    target: float
    diff_pct: float
    magnitude: str
    fixed: bool
    rings: tuple[np.ndarray, ...]
    anchor: tuple[float, float]


@dataclass(frozen=True, slots=True)
class PreviewPeriod:
    """Un periodo que tiene contorno: su código, su nombre, su orden en el plan (su color) y su fecha de fin (la de su leyenda)."""

    period: str
    name: str
    rank: int
    end_date: datetime.date


@dataclass(frozen=True, slots=True)
class PreviewFinding:
    """Un hallazgo con su lugar (``place``: ``(x, y)`` absolutos; ``None`` si no lo tiene): su ``code``, su ``text`` ya en el idioma pedido, su ``severity`` (``warning`` o ``error``) y la ``phase`` o el
    ``front`` y el ``period`` a que se refiere (``""`` si no)."""

    code: str
    text: str
    severity: str
    place: tuple[float, float] | None
    phase: str
    front: str
    period: str


@dataclass(frozen=True, slots=True, eq=False)
class AdvancesPreview:
    """La vista previa de los avances de un plan: su ``plan`` (código) y ``plan_name``, la ``magnitude``, los ``fronts``, los ``periods`` con contorno, los ``contours``, los ``findings``, si se ha
    ``calculated`` y, si «Calcular» lo rechazó, su causa (``reason``; ``""`` si no)."""

    plan: str
    plan_name: str
    magnitude: str
    fronts: tuple[PreviewFront, ...]
    periods: tuple[PreviewPeriod, ...]
    contours: tuple[PreviewContour, ...]
    findings: tuple[PreviewFinding, ...]
    calculated: bool
    reason: str


@dataclass(frozen=True, slots=True, eq=False)
class PreviewShape:
    """Una marca o una fase: su ``name``, su ``kind`` (``polygon``, ``line`` o ``point``), su ``rank`` (su color: el lugar de su orden de prioridad, desde 0) y su ``priority`` (el orden que dio la persona),
    sus ``parts`` (``polygon``: los anillos abiertos, el exterior y sus huecos; ``line``: los caminos; ``point``: ``(m, 2)``), si ``counts`` para la producción, si es ``rest`` («el resto») y su
    ``area_m2`` (la de la geometría de una fase calculada; ``None`` en una marca)."""

    name: str
    kind: str
    rank: int
    priority: int
    parts: tuple[np.ndarray, ...]
    counts: bool
    rest: bool
    area_m2: float | None


@dataclass(frozen=True, slots=True, eq=False)
class PhasesPreview:
    """La vista previa de las fases: el ``mode`` de la petición, el ``code`` de la partición, el contorno del recinto (``enclosure``, sus anillos) y su área, las ``marks`` (o las fases de la capa
    dibujada), las ``phases`` calculadas (vacías antes de calcular o si no se puede crear), los ``findings`` y si se ha ``calculated``."""

    mode: str
    code: str
    enclosure: tuple[np.ndarray, ...]
    enclosure_area_m2: float | None
    marks: tuple[PreviewShape, ...]
    phases: tuple[PreviewShape, ...]
    findings: tuple[PreviewFinding, ...]
    calculated: bool
    name: str = ""

    @property
    def shown(self) -> str:
        """Cómo se llama la partición en lo que se dibuja (UI-08; T57): el nombre que escribió la persona en el diálogo y, sin él (una comprobación no crea nada), «Partición n» o «Partición»; nunca el código."""
        return self.name.strip() or partition_fallback(self.code)


# --- Las fases ---------------------------------------------------------------------------------------------------------------------------


def _finding(item: Any, language: str) -> PreviewFinding:
    """Un hallazgo de las fases o de los avances como lo dibuja la vista previa."""
    place = None if item.place is None else (float(item.place[0]), float(item.place[1]))
    return PreviewFinding(item.code, item.text(language), str(item.severity), place, str(getattr(item, "phase", "")), str(getattr(item, "front", "")), str(getattr(item, "period", "")))


def _enclosure_area(prepared: Any) -> float:
    """El área del recinto (la de sus polígonos: el anillo exterior menos sus huecos)."""
    total = 0.0
    for polygon in prepared.enclosure:
        rings = [_open(ring) for ring in polygon.rings]
        total += abs(_area(rings[0])) - sum(abs(_area(hole)) for hole in rings[1:])
    return total


def _mark_shape(mark: Any, rank: int) -> PreviewShape:
    parts = tuple(_open(part) if mark.kind == "polygon" else _frozen(part) for part in mark.parts)
    return PreviewShape(mark.name, mark.kind, rank, int(mark.order), parts, bool(mark.counts), bool(mark.rest), None)


def _drawn_shape(item: Any, rank: int) -> PreviewShape:
    parts = tuple(_open(ring) for rings in item.polygons for ring in rings)
    return PreviewShape(item.spec.name, "polygon", rank, int(item.spec.order), parts, bool(item.spec.counts), bool(item.spec.rest), None)


def phases_preview(prepared: Any, calculation: Any = None, language: str = "es", name: str = "") -> PhasesPreview:
    """La vista previa de las fases de ``prepared`` (:class:`~reserves.phases_store.PreparedPhases`: lo que lee y comprueba «Definir fases…», «Comprobar fases…» o «Reparar fases…») y, si ya se calculó,
    de ``calculation`` (:class:`~reserves.phases_store.PhasesCalculation`): el recinto, las marcas (o las fases de la capa dibujada), las fases resultantes y los hallazgos en su lugar. ``name``: el nombre que
    la persona escribió para la partición (T57: es lo que enseña la leyenda, no el código). Solo lee."""
    job = prepared.job
    if job is not None:
        ordered = sorted(job.marks, key=lambda mark: (mark.order, mark.name))
        marks = tuple(_mark_shape(mark, rank) for rank, mark in enumerate(ordered))
    else:
        ordered = sorted(prepared.drawn, key=lambda item: (item.spec.order, item.spec.name))
        marks = tuple(_drawn_shape(item, rank) for rank, item in enumerate(ordered))
    ranks = {shape.name: shape.rank for shape in marks}
    shapes: list[PreviewShape] = []
    findings: tuple[PreviewFinding, ...] = ()
    area: float | None = None
    if calculation is not None:
        area = float(calculation.enclosure_area_m2)
        partition = calculation.partition
        if partition is not None:
            for index, phase in enumerate(partition.phases):
                parts = tuple(_open(ring) for rings in phase.polygons for ring in rings)
                spec = phase.spec
                shapes.append(PreviewShape(phase.name, "polygon", ranks.get(phase.name, index), int(spec.order), parts, bool(spec.counts), bool(spec.rest),
                                           None if phase.area_m2 is None else float(phase.area_m2)))
        findings = tuple(_finding(item, language) for item in calculation.findings)
    else:
        area = _enclosure_area(prepared)
    enclosure = tuple(_open(ring) for polygon in prepared.enclosure for ring in polygon.rings)
    return PhasesPreview(str(prepared.request.mode), str(prepared.request.code), enclosure, area, marks, tuple(shapes), findings, calculation is not None, str(name))


# --- Los avances -------------------------------------------------------------------------------------------------------------------------


def _midpoint(points: np.ndarray) -> tuple[float, float]:
    """El punto medio de ``points`` por su longitud (el único vértice de un punto)."""
    if len(points) == 1:
        return (float(points[0, 0]), float(points[0, 1]))
    parts = np.hypot(*np.diff(points, axis=0).T)
    total = float(parts.sum())
    if total <= 0.0:
        return (float(points[0, 0]), float(points[0, 1]))
    ends = np.cumsum(parts)
    index = min(int(np.searchsorted(ends, total / 2.0)), len(parts) - 1)
    before = float(ends[index - 1]) if index > 0 else 0.0
    fraction = (total / 2.0 - before) / float(parts[index])
    found = points[index] + fraction * (points[index + 1] - points[index])
    return (float(found[0]), float(found[1]))


def _largest(rings: Sequence[np.ndarray]) -> np.ndarray:
    return max(rings, key=lambda ring: abs(_area(ring)))


def _box_center(ring: np.ndarray) -> tuple[float, float]:
    return (float((ring[:, 0].min() + ring[:, 0].max()) / 2.0), float((ring[:, 1].min() + ring[:, 1].max()) / 2.0))


def _front(rank: int, front: Front, item: FrontInput, phases: dict[str, Any]) -> PreviewFront:
    start = _frozen(item.start_xy)
    domain: list[np.ndarray] = []
    for name in front.domain:
        found = phases.get(name)
        if found is not None:
            domain.extend(_open(ring) for polygon in found.polygons for ring in polygon.rings)
    azimuth = front.azimuth_deg if front.mode == "azimuth" else None
    origin = None if azimuth is None else _midpoint(start)
    side = 0.0
    anchor = None
    if domain:
        everything = np.concatenate(domain)
        side = max(float(np.ptp(everything[:, 0])), float(np.ptp(everything[:, 1])))
        anchor = _box_center(_largest(domain))
    length = max(ARROW_FRACTION * side, MIN_ARROW_M)
    return PreviewFront(front.code, front.shown, rank, front.mode, None if azimuth is None else float(azimuth), start, origin, length, tuple(domain), tuple(front.domain), anchor)


def _contour(row: Any, rank: int) -> PreviewContour:
    rings = tuple(_open(ring) for ring in row.lines)
    outer = _largest(rings)
    top = outer[np.lexsort((outer[:, 0], -outer[:, 1]))[0]]  # el vértice más al norte (a igual y, el más al oeste): un sitio fijo
    return PreviewContour(row.front, row.front_name, row.period, row.period_name, rank, row.start_date, row.end_date, float(row.years), float(row.position_m), float(row.reached), float(row.target),
                          float(row.diff_pct), str(row.magnitude), bool(row.fixed), rings, (float(top[0]), float(top[1])))


def advances_preview_steps(source: Any, calculation: Any = None, language: str = "es") -> Generator[None, None, AdvancesPreview]:
    """Los pasos de :func:`advances_preview`: uno al armar los frentes y **uno por cada frente y periodo** (sacar su contorno cuesta lo de vectorizar una máscara de celdas), de modo que quien los dibuja
    cede el hilo entre ellos; cerrarlo a mitad no deja nada (no escribe ni guarda nada). El resultado es el ``StopIteration.value``."""
    job: AdvanceJob = getattr(source, "job", source)
    plan = job.plan
    inputs = {item.front: item for item in job.fronts}
    phases = {phase.name: phase for phase in job.phases}
    fronts = tuple(_front(rank, front, inputs[front.code], phases) for rank, front in enumerate(plan.fronts) if front.code in inputs)
    yield
    contours: list[PreviewContour] = []
    outcome = None if calculation is None else calculation.outcome
    calibration = None if calculation is None else calculation.calibration
    if outcome is not None and calibration is not None and calibration.window is not None:
        for coordinate in calibration.coordinates:
            for index in range(len(plan.periods)):
                row = advance_layer.contour_row(job, calibration, outcome, coordinate, index)
                if row is not None:
                    contours.append(_contour(row, index))
                yield
    ends = {} if outcome is None else {item.period: item.end for item in outcome.dates}
    drawn = {item.period for item in contours}
    periods = tuple(PreviewPeriod(period.code, period.shown, index, ends[period.code]) for index, period in enumerate(plan.periods) if period.code in drawn and period.code in ends)
    if calculation is None:
        items = tuple(getattr(source, "warnings", ()))
    else:
        items = tuple(calculation.findings)
    reason = "" if calculation is None or calculation.reason is None else str(calculation.reason_text(language))
    magnitude = plan.magnitude if outcome is None else outcome.magnitude
    return AdvancesPreview(plan.code, plan.name, str(magnitude or "t"), fronts, periods, tuple(contours), tuple(_finding(item, language) for item in items), calculation is not None, reason)


def advances_preview(source: Any, calculation: Any = None, language: str = "es") -> AdvancesPreview:
    """La vista previa de los avances de ``source`` (:class:`~reserves.advance_store.PreparedAdvances`, o el :class:`~reserves.plan_model.AdvanceJob` de un caso sin proyecto) y, si ya se calculó, de
    ``calculation`` (:class:`~reserves.advance_run.AdvanceCalculation`): :func:`advances_preview_steps` de una vez. Antes de calcular, los frentes (el arranque, la flecha y el dominio) y los avisos de
    preparar; tras calcular, también los contornos y los hallazgos del cálculo, o su causa si lo rechazó. Solo lee."""
    work = advances_preview_steps(source, calculation, language)
    while True:
        try:
            next(work)
        except StopIteration as done:
            found: AdvancesPreview = done.value
            return found


# --- La caja ---------------------------------------------------------------------------------------------------------------------------------


def extent(found: PhasesPreview | AdvancesPreview) -> tuple[float, float, float, float] | None:
    """La caja ``(xmin, ymin, xmax, ymax)`` **absoluta** (float64) de todo lo que dibuja la vista previa ``found`` (T62, M-2; UI-12: la Vista 3D se acerca a ella al activar la vista previa): de las
    fases, el recinto, cada marca (polígono, línea o punto) y cada fase calculada; de los avances, el arranque de cada frente con la punta de su flecha, el contorno de su dominio y los contornos de los
    avances calculados. Los hallazgos no cuentan (un solo hallazgo lejano no debe alejar la vista). ``None`` si no hay nada que dibujar."""
    groups: list[np.ndarray] = []
    if isinstance(found, PhasesPreview):
        groups += [*found.enclosure, *(part for shape in (*found.marks, *found.phases) for part in shape.parts)]
    else:
        for front in found.fronts:
            groups += [front.start, *front.domain]
            if front.arrow_tip is not None:
                groups.append(np.array([front.arrow_tip], dtype=np.float64))
        groups += [ring for contour in found.contours for ring in contour.rings]
    points = [np.asarray(group, dtype=np.float64).reshape(-1, 2) for group in groups if len(group)]
    if not points:
        return None
    every = np.concatenate(points)
    return (float(every[:, 0].min()), float(every[:, 1].min()), float(every[:, 0].max()), float(every[:, 1].max()))
