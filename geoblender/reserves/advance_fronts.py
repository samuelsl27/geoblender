# SPDX-License-Identifier: GPL-3.0-or-later
"""El plan de avances por frentes: la calibración de todos y la excavación combinada (spec 022, T15; HU-022-2; RF-022-10, 12, 13, 14; plan 022 §5.4 A7, A9, §5.7 P-9, H-8; ADR-0034).

:func:`calibrate_plan_steps` (y :func:`calibrate_plan`, de una vez) hace con un :class:`~reserves.plan_model.AdvanceJob` lo que A9 pide del plan entero, **sin proyecto**:

1. Valida el plan (:meth:`~reserves.plan_model.Plan.validate`: estructura, rangos, repartos del 100 %, **dominios disjuntos**, P-9) y lo que falta (el calendario) **antes de preparar
   nada**. Con un periodo «el resto», antes mide lo alcanzable de cada frente (``V(d_máx)``) y el total es su suma (A7: «hasta agotar los dominios»).
2. Prepara un :class:`~reserves.advance_calibrate.KernelEvaluator` por frente (por distancia, con la distancia por el recinto en pasos) y calibra cada uno contra **su** objetivo
   acumulado ``Σ reparto(f, j) × objetivo(j)`` (:func:`~reserves.advance_calendar.front_targets`; los dominios son disjuntos, así que los frentes son independientes y se calibran
   uno a uno, en el orden del plan: sin paralelismo, bit a bit lo mismo). Cada periodo es una de tres cosas (ver ``advance_calibrate``): **calibrado** (la posición que da su
   acumulado dentro de la tolerancia, referida al objetivo del periodo), **sin avance** (reparto del 0 %: el frente no se mueve, sin error) o **fijado** a mano (el contorno del
   área avanzada, RF-022-14; los posteriores se calibran contra lo ya excavado, D-9).
3. Ensambla la **excavación combinada** ``E[k]`` de cada periodo: el mínimo de la de los frentes, cada uno actuando solo en su dominio; fuera de todo dominio, la partida bit a bit. Va en
   la **ventana de todos los frentes** (la caja que cubre las ventanas de los frentes con algo que calibrar), una por periodo y de solo lectura: lo que compone el MDT (T16) y cubica
   la 011 (T22). Un frente sin celdas con dato que cuenten (``empty``) no pone nada.

Lo que da (:class:`PlanCalibration`, en el ``result`` del último :class:`~core.project.model.Progress`): las fechas (:class:`~reserves.plan_model.PeriodDates`), la calibración de cada
frente (:class:`~reserves.advance_calibrate.FrontCalibration`), los avances **por periodo y, dentro, por frente** (:class:`~reserves.plan_model.AdvanceResult`: posición, alcanzado,
objetivo, diferencia, evaluaciones y si está fijado), la ventana, las excavaciones y los avisos (``res.advance_fixed_clipped``). Un frente que no llega a su objetivo es un rechazo
(``res.advance_domain_exhausted``, ``res.advance_jump``; RF-022-13): ningún resultado, ni se reparte la diferencia en otro frente o periodo.

Puro: nada se guarda ni se escribe (el proyecto, las superficies y las operaciones son de T29 a T33); cerrar el generador a mitad no deja nada; las entradas del trabajo no se
modifican; mismas entradas, mismo resultado bit a bit. Python puro con numpy (nivel 10).

**Las rampas por guía de los avances** (spec 032, T20; RF-032-22 con la DIFF-022j de la spec 022): con ``job.ramps``, tras ensamblar la excavación combinada, cada periodo, en
su orden, parte de ``mín(E[k], E'[k−1])`` (lo que excavó una rampa de un avance anterior **sigue excavado**; ``E'[−1]`` es la partida) y en ella se insertan las rampas de cada
frente en ese periodo (``design.pit_guide_front.front_steps``, con las reglas de la 032: la cara general del frente **sin ninguna rampa por guía** —``E[k]``, la del frente
sin las suyas ni las de los avances anteriores (spec 032, T33)—, el asiento, la banda, la inserción en los bancos del frente
con su perfil, las comprobaciones —la banda fuera del dominio del frente es un rechazo— y las cifras), con ``E'[k−1]`` como superficie de partida del avance (el tope de
«dentro»). La excavación del periodo pasa a ser la que lleva sus rampas (``E'[k]``) y la ventana crece, si hace falta, hasta cubrir lo que excavan; cada rampa, con sus cifras,
va en :attr:`PlanCalibration.ramps` (:class:`AdvanceRamp`) **por avance**. **La calibración no se rehace** (las posiciones son las del frente sin rampas: la rampa se inserta
después de calibrar), pero **su desmonte de más cuenta en lo alcanzado** (spec 032, T31; RF-022-12; decisión menor de la sesión principal, revisable): del primer avance con
rampas de un frente en adelante, lo alcanzado es ``V(E'[k])`` (el mismo kernel, :meth:`~reserves.advance_calibrate.KernelEvaluator.measure_steps`) y, si con ello la diferencia
pasa de la tolerancia del periodo (H-5) y sin la rampa no pasaba, el aviso ``res.advance_ramp_off_target`` con la rampa, el avance y lo alcanzado. **Los hallazgos de cada
rampa** (spec 032, T32; RF-032-16 y 18; los de ``design.pit_guide_report.check``: la banda fuera del dominio del frente ya es un rechazo, RF-032-17) van con los del plan, tras ese
aviso y en el orden de las rampas: el tramo en terraplén (``res.advance_ramp_fill``, con su longitud, sus abscisas y su volumen) y la berma que deja estrecha
(``res.advance_ramp_berm_narrow``, con el banco y el ancho que queda), cada uno con el frente, el avance y su lugar. Sin rampas por guía, nada cambia (bit a bit).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Generator, Iterator, Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import numpy as np

from ..core.i18n import format_number
from .messages import Fixed
from ..core.project.model import Progress
from .advance_calendar import FrontTarget, front_targets, schedule
from .advance_calibrate import FrontCalibration, KernelEvaluator, _evaluate, _progress, solve_front_steps
from .phases_model import place_text
from .plan_model import AdvanceFinding, AdvanceJob, AdvanceResult, PeriodDates
from .volumes import STEP_BUDGET_S, step_budget

if TYPE_CHECKING:
    from ..design.pit_guide_front import FrontGuided

__all__ = ["AdvanceRamp", "FrontCoordinate", "PlanCalibration", "calibrate_plan", "calibrate_plan_steps"]


@dataclass(frozen=True, slots=True, eq=False)
class FrontCoordinate:
    """La coordenada de un frente (T17; RF-022-16): lo que hace falta para medir la distancia a su cresta, ``u = d − s``, en cada celda de su dominio al final de cada periodo (la
    restauración progresiva, A10). ``front`` es su código, ``window`` (filas y columnas de la rejilla del trabajo) la ventana del frente, ``domain`` las celdas de la ventana que tocan
    las fases de su dominio y ``s`` la coordenada del frente en ella (m: por azimut, la proyección; por distancia, la distancia por el recinto, ``NaN`` donde el camino no llega). Los
    arrays son de la ventana y de solo lectura."""

    front: str
    window: tuple[slice, slice]
    domain: np.ndarray
    s: np.ndarray


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceRamp:
    """Una rampa por guía insertada en el frente de un avance (spec 032, T20; RF-032-22): el ``front`` y el ``period`` (sus códigos) y la rampa (``ramp``:
    :class:`~design.pit_guide_front.FrontGuided`, su eje, su banda, su inserción, sus hallazgos y sus cifras)."""

    front: str
    period: str
    ramp: FrontGuided

    @property
    def code(self) -> str:
        """El código de la rampa."""
        return self.ramp.code

    @property
    def values(self) -> Mapping[str, float | int | None]:
        """Las cifras de la rampa en este avance (por la clave de ``design.pit_guide_report.FIGURE_KEYS``)."""
        return self.ramp.values


@dataclass(frozen=True, slots=True, eq=False)
class PlanCalibration:
    """La calibración de un plan: ``plan`` (su código), las fechas de cada periodo (``dates``), la calibración de cada frente (``fronts``, en el orden del plan), los avances por periodo
    y dentro por frente (``results``), la ``window`` (filas y columnas de la rejilla del trabajo que cubren los frentes con algo que calibrar; ``None`` si ninguno), la excavación
    combinada de cada periodo (``excavations``: arrays de la ventana, de solo lectura, ``excavations[k]`` es la del periodo ``k``; la partida fuera de todo dominio), los avisos
    (``findings``) y, por frente con algo que calibrar y en el orden del plan, su coordenada (``coordinates``, T17: la ventana, el dominio y ``s`` que miden ``u = d − s``). Con rampas
    por guía (spec 032, T20), la excavación de cada periodo es la que las lleva y ``ramps`` da cada una por avance (:class:`AdvanceRamp`), en el orden de los periodos y los frentes."""

    plan: str
    dates: tuple[PeriodDates, ...]
    fronts: tuple[FrontCalibration, ...]
    results: tuple[AdvanceResult, ...]
    window: tuple[slice, slice] | None
    excavations: tuple[np.ndarray, ...]
    findings: tuple[AdvanceFinding, ...]
    coordinates: tuple[FrontCoordinate, ...] = ()
    ramps: tuple[AdvanceRamp, ...] = ()

    def result(self, front: str, period: str) -> AdvanceResult:
        """El avance del frente ``front`` en el periodo ``period`` (sus códigos); :class:`KeyError` si no está."""
        for item in self.results:
            if item.front == front and item.period == period:
                return item
        raise KeyError(f"el plan «{self.plan}» no tiene el avance «{front}/{period}»")


def calibrate_plan_steps(job: AdvanceJob, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de calibrar el plan de ``job``, de ``budget_s`` como mucho cada uno (cancelables: cerrar el generador no deja nada); el último lleva la :class:`PlanCalibration` en
    ``result``. Los rechazos para el usuario (``ResError``: el plan, lo que falta, el dominio agotado, el salto…) salen **al avanzar**, antes de crear nada."""
    if not isinstance(job, AdvanceJob):
        raise TypeError(f"se calibra un AdvanceJob, no {job!r}")
    budget = step_budget(budget_s)
    return _progress(_work(job, budget), budget, "Plan calibrado")


def calibrate_plan(job: AdvanceJob) -> PlanCalibration:
    """:func:`calibrate_plan_steps` de una vez: la :class:`PlanCalibration`. Mismos rechazos."""
    last: Progress | None = None
    for last in calibrate_plan_steps(job):
        pass
    if last is None or not isinstance(last.result, PlanCalibration):  # inalcanzable: el último paso lo lleva
        raise RuntimeError("el plan no dio resultado")
    return last.result


def _work(job: AdvanceJob, budget_s: float) -> Generator[str, None, PlanCalibration]:
    plan = job.plan
    plan.validate()
    ordered = list(plan.fronts)
    evaluators: dict[str, KernelEvaluator] = {}
    total: float | None = None
    if any(period.is_rest for period in plan.periods) and ordered:
        # «el resto»: lo que queda hasta agotar los dominios, es decir, lo alcanzable de todos los frentes (A7)
        reachable: list[float] = []
        for front in ordered:
            evaluators[front.code] = yield from _prepare(job, front.code)
            evaluator = evaluators[front.code]
            reachable.append((yield from _evaluate(evaluator, evaluator.upper_m, f"Midiendo lo que alcanza el frente «{front.shown}»…")))
        total = math.fsum(reachable)
    dates = schedule(plan, total=total)
    targets = front_targets(plan, dates)
    snapshots: dict[tuple[str, str], np.ndarray] = {}
    calibrations: list[FrontCalibration] = []
    for front in ordered:
        if front.code not in evaluators:
            evaluators[front.code] = yield from _prepare(job, front.code)
        evaluator = evaluators[front.code]
        mine = tuple(item for item in targets if item.front == front.code)

        def keep(period: str, evaluator: KernelEvaluator = evaluator, code: str = front.code) -> None:
            if not evaluator.empty:
                snapshots[code, period] = evaluator.excavation  # una vista de solo lectura: asentar crea una copia nueva, no la cambia

        calibrations.append((yield from _calibrate(job, front.code, mine, evaluator, keep, budget_s)))
    window, excavations = _combine(job, evaluators, snapshots)
    window, excavations, ramps = yield from _guide_ramps(job, evaluators, window, excavations, budget_s)
    calibrations, ramp_findings = yield from _ramps_reached(job, evaluators, calibrations, window, excavations, ramps)
    results = tuple(next(item for item in calibration.results if item.period == period.code)
                    for period in plan.periods for calibration in calibrations)
    findings = (*(item for calibration in calibrations for item in calibration.findings), *ramp_findings, *_guide_findings(job, ramps))
    coordinates = tuple(FrontCoordinate(front.code, evaluators[front.code].window, evaluators[front.code].domain, evaluators[front.code].coordinate)
                        for front in ordered if not evaluators[front.code].empty)
    return PlanCalibration(plan.code, dates, tuple(calibrations), results, window, excavations, findings, coordinates, ramps)


def _prepare(job: AdvanceJob, code: str) -> Generator[str, None, KernelEvaluator]:
    """Prepara el evaluador del frente ``code`` (los pasos de su preparación: por distancia, la distancia por el recinto, con el nombre del frente en el mensaje)."""
    steps = KernelEvaluator.prepare(job, code)
    try:
        while True:
            yield next(steps)
    except StopIteration as stop:
        return stop.value  # type: ignore[no-any-return]


def _calibrate(job: AdvanceJob, code: str, targets: tuple[FrontTarget, ...], evaluator: KernelEvaluator, keep: Callable[[str], None],
               budget_s: float) -> Generator[str, None, FrontCalibration]:
    """La calibración del frente ``code``: los pasos del resolutor reenviados como mensajes."""
    found: FrontCalibration | None = None
    steps = solve_front_steps(job.plan, code, targets, evaluator, budget_s=budget_s, after_period=keep)
    try:
        for progress in steps:
            if isinstance(progress.result, FrontCalibration):
                found = progress.result
            else:
                yield progress.message
    finally:
        steps.close()
    if found is None:  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("la calibración del frente no dio resultado")
    return found


def _combine(job: AdvanceJob, evaluators: dict[str, KernelEvaluator], snapshots: dict[tuple[str, str], np.ndarray]
             ) -> tuple[tuple[slice, slice] | None, tuple[np.ndarray, ...]]:
    """La ventana de los frentes y la excavación combinada de cada periodo: el mínimo de las de los frentes sobre la partida (cada frente actúa solo en su dominio: fuera de él su
    excavación es la partida)."""
    active = [(code, evaluator) for code, evaluator in evaluators.items() if not evaluator.empty]
    if not active:
        return None, ()
    boxes = [evaluator.window for _code, evaluator in active]
    rows = slice(min(box[0].start for box in boxes), max(box[0].stop for box in boxes))
    cols = slice(min(box[1].start for box in boxes), max(box[1].stop for box in boxes))
    start = job.start[rows, cols]
    found: list[np.ndarray] = []
    for period in job.plan.periods:
        combined = start.copy()
        for code, evaluator in active:
            local_rows, local_cols = evaluator.window
            inner = (slice(local_rows.start - rows.start, local_rows.stop - rows.start), slice(local_cols.start - cols.start, local_cols.stop - cols.start))
            combined[inner] = np.minimum(combined[inner], snapshots[code, period.code])
        combined.flags.writeable = False
        found.append(combined)
    return (rows, cols), tuple(found)


# --- Las rampas por guía de los avances (spec 032, T20) ---------------------------------------------------------------------


def _front_domain(job: AdvanceJob, evaluator: KernelEvaluator) -> np.ndarray:
    """El dominio del frente de ``evaluator`` en la rejilla entera (vacío si no tiene nada que calibrar)."""
    found = np.zeros(job.grid.shape, dtype=bool)
    if not evaluator.empty:
        found[evaluator.window] = evaluator.domain
    return found


def _guide_ramps(job: AdvanceJob, evaluators: dict[str, KernelEvaluator], window: tuple[slice, slice] | None, excavations: tuple[np.ndarray, ...],
            budget_s: float) -> Generator[str, None, tuple[tuple[slice, slice] | None, tuple[np.ndarray, ...], tuple[AdvanceRamp, ...]]]:
    """Las rampas por guía de los avances en la excavación combinada (véase el módulo): la ventana, las excavaciones con ellas y cada rampa por avance. Sin rampas, lo mismo."""
    if not job.ramps:
        return window, excavations, ()
    from ..design.pit_guide_front import GuidedFront, front_steps  # solo con rampas por guía: el plan sin ellas no carga la cadena de la 032
    start = job.start
    previous = start
    surfaces: list[np.ndarray] = []
    found: list[AdvanceRamp] = []
    for index, period in enumerate(job.plan.periods):
        current = np.array(start, dtype=np.float64)
        if window is not None:
            current[window] = excavations[index]
        bare = current.copy()  # el frente sin ninguna rampa por guía: la guía, la cara y el asiento (spec 032, T33)
        with np.errstate(invalid="ignore"):
            current = np.where(previous < current, previous, current)  # lo excavado en un avance anterior (también por una rampa) sigue excavado
        for front in job.plan.fronts:
            mine = [item.ramp for item in job.ramps if item.front == front.code and item.period == period.code]
            if not mine:
                continue
            given = job.front_input(front.code)
            profile = given.profile
            steps = front_steps(current, job.grid, mine, ground=start, before=previous, final=given.final, domain=_front_domain(job, evaluators[front.code]),
                                height_m=profile.height_m, face_deg=profile.face_deg, berm_m=profile.berm_m, anchor_m=profile.anchor_m, plain=bare,
                                budget_s=budget_s)
            guided: GuidedFront | None = None
            try:
                while True:
                    yield next(steps).message
            except StopIteration as stop:
                guided = stop.value
            finally:
                steps.close()
            assert isinstance(guided, GuidedFront)  # front_steps siempre termina con su resultado
            current = np.array(guided.surface, dtype=np.float64)
            found.extend(AdvanceRamp(front.code, period.code, ramp) for ramp in guided.ramps)
        surfaces.append(current)
        previous = current
    with np.errstate(invalid="ignore"):
        changed = np.zeros(job.grid.shape, dtype=bool)
        for surface in surfaces:
            changed |= ~((surface == start) | (np.isnan(surface) & np.isnan(start)))
    rows_of = np.flatnonzero(changed.any(axis=1))
    cols_of = np.flatnonzero(changed.any(axis=0))
    if rows_of.size:
        r0, r1, c0, c1 = int(rows_of[0]), int(rows_of[-1]) + 1, int(cols_of[0]), int(cols_of[-1]) + 1
        if window is not None:
            r0, r1 = min(r0, window[0].start), max(r1, window[0].stop)
            c0, c1 = min(c0, window[1].start), max(c1, window[1].stop)
        window = (slice(r0, r1), slice(c0, c1))
    if window is None:  # inalcanzable: una rampa tiene un frente con dominio, y eso da ventana
        return window, excavations, tuple(found)
    placed: list[np.ndarray] = []
    for surface in surfaces:
        part = np.array(surface[window], dtype=np.float64)
        part.flags.writeable = False
        placed.append(part)
    return window, tuple(placed), tuple(found)


def _guide_findings(job: AdvanceJob, ramps: tuple[AdvanceRamp, ...]) -> tuple[AdvanceFinding, ...]:
    """Los hallazgos de cada rampa por guía (véase el módulo; spec 032, T32): de cada una, en su orden, sus tramos en terraplén (``res.advance_ramp_fill``) y sus bermas estrechas
    (``res.advance_ramp_berm_narrow``) como avisos del avance, con el frente y su lugar."""
    if not ramps:
        return ()
    from ..design.pit_guide_front import FILL_TOLERANCE_M  # solo con rampas por guía: el plan sin ellas no carga la cadena de la 032

    plan = job.plan
    names = {period.code: period.shown for period in plan.periods}
    found: list[AdvanceFinding] = []
    for item in ramps:
        guided = item.ramp
        advance = f"{plan.front(item.front).shown} · {names[item.period]}"
        fills = iter(guided.fills)
        for finding in guided.findings:
            place = (float(finding.place[0]), float(finding.place[1]))
            where = place_text(*place)
            if finding.kind == "ramp_fill":
                stretch = next(fills)
                found.append(AdvanceFinding("res.advance_ramp_fill", item.period, item.front, place, length_m=stretch.length_m, volume_m3=stretch.volume_m3, values={
                    "ramp": guided.name, "advance": advance, "length": Fixed(stretch.length_m, 2), "start": Fixed(stretch.start_m, 2), "end": Fixed(stretch.end_m, 2), "place": where,
                    "value": Fixed(stretch.volume_m3, 1), "tolerance": Fixed(FILL_TOLERANCE_M, 2)}))
            elif finding.kind == "berm_width":
                found.append(AdvanceFinding("res.advance_ramp_berm_narrow", item.period, item.front, place, values={
                    "ramp": guided.name, "advance": advance, "bench": "" if finding.bench is None else finding.bench, "place": where, "value": Fixed(float(finding.value or 0.0), 2),
                    "berm": Fixed(float(finding.limit or 0.0), 2)}))
    return tuple(found)


def _measure(evaluator: KernelEvaluator, surface: np.ndarray, message: str) -> Generator[str, None, float]:
    steps = evaluator.measure_steps(surface)
    try:
        while True:
            next(steps)
            yield message
    except StopIteration as stop:
        return float(stop.value)


def _ramps_reached(job: AdvanceJob, evaluators: dict[str, KernelEvaluator], calibrations: list[FrontCalibration], window: tuple[slice, slice] | None,
                   excavations: tuple[np.ndarray, ...], ramps: tuple[AdvanceRamp, ...]) -> Generator[str, None, tuple[list[FrontCalibration], tuple[AdvanceFinding, ...]]]:
    """Lo alcanzado con las rampas por guía (véase el módulo; spec 032, T31): de cada frente con rampas, desde el primer periodo con alguna, ``V`` de la excavación con ellas, y el aviso
    ``res.advance_ramp_off_target`` del avance que la rampa saca de la tolerancia. Las posiciones no cambian; sin rampas, lo mismo."""
    if not ramps or window is None:
        return calibrations, ()
    plan = job.plan
    order = {period.code: index for index, period in enumerate(plan.periods)}
    first: dict[str, int] = {}
    for item in ramps:
        first[item.front] = min(first.get(item.front, len(order)), order[item.period])
    tolerance = plan.effective_tolerance_pct
    unit = "t" if plan.effective_magnitude == "t" else "m³"
    names = {period.code: period.shown for period in plan.periods}
    found: list[FrontCalibration] = []
    findings: list[AdvanceFinding] = []
    for calibration in calibrations:
        evaluator = evaluators[calibration.front]
        start_at = first.get(calibration.front)
        if start_at is None or evaluator.empty:
            found.append(calibration)
            continue
        front = plan.front(calibration.front)
        results: list[AdvanceResult] = []
        for result in calibration.results:
            index = order[result.period]
            if index < start_at:
                results.append(result)
                continue
            surface = np.array(job.start, dtype=np.float64)
            surface[window] = excavations[index]
            reached = yield from _measure(evaluator, surface[evaluator.window], f"Midiendo lo que alcanza el frente «{front.shown}» con sus rampas por guía…")
            updated = replace(result, reached=reached)
            results.append(updated)
            limit = tolerance / 100.0 * result.period_target
            if result.period_target <= 0.0 or abs(updated.diff) <= limit or abs(result.diff) > limit:
                continue
            mine = [item for item in ramps if item.front == result.front and order[item.period] <= index]
            place = tuple(float(value) for value in mine[-1].ramp.guide.points[0][:2])
            cut = math.fsum(float(item.values["des.pit_guide_cut_m3"] or 0.0) for item in mine)
            findings.append(AdvanceFinding("res.advance_ramp_off_target", result.period, result.front, (place[0], place[1]), volume_m3=cut, values={
                "ramp": ", ".join(item.ramp.name for item in mine), "advance": f"{front.shown} · {names[result.period]}", "value": format_number(cut, 0),
                "reached": format_number(updated.reached, 0), "target": format_number(updated.target, 0), "unit": unit, "diff": format_number(updated.diff_pct, 2),
                "tolerance": tolerance}))
        found.append(replace(calibration, results=tuple(results)))
    return found, tuple(findings)
