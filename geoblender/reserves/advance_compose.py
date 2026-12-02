# SPDX-License-Identifier: GPL-3.0-or-later
"""La composición del MDT de cada avance (spec 022, T16; HU-022-3; RF-022-15; plan 022 §5.4 A10, §2.1, §5.3.2; ADR-0034; CE-022-05, parte sin proyecto).

Con un :class:`~reserves.plan_model.AdvanceJob` y su :class:`~reserves.advance_fronts.PlanCalibration` (la excavación combinada de cada periodo, en la ventana de los frentes y con
la partida donde nada se excava), :func:`compose_steps` (y :func:`compose`, de una vez) da el **MDT** de cada periodo, **en toda la rejilla del proyecto**, compuesto en este orden y
**con cada paso anotado** (:class:`~reserves.plan_model.MdtStep`: el área en m² y el volumen en m³ que cambia):

1. la **partida** (el área con dato);
2. la **excavación** ``E[k]`` de la calibración;
3. el **relleno del hueco** y 4. la **escombrera** declarados para ese periodo (``Fill.period``; superficies de la versión o del proyecto: un «solo relleno» de la 014, un
   cuerpo apoyado de la 016 o una importada, D-3): cada una es la **forma completa** al final del periodo, no un espesor, y se pone con ``M = máx(M, S)`` donde tiene dato
   (``NaN``: sin dato, no cambia nada);
5. la **restauración** progresiva (RF-022-16, T17): con la superficie restaurada del trabajo (``job.restored``, de la versión o del proyecto: la misma rejilla), el retraso y el ángulo
   de transición del plan (**sin valor por defecto**, D-7: sin ellos, ``res.advance_param_missing``), en cada celda **excavada** con ``R > E`` y la distancia por el recinto (o por
   azimut) a la cresta de **su** frente al final del periodo, ``u = d − s``, **mayor** que el retraso, el MDT sube a ``máx(M, mín(R, E + (u − lag)·tan ángulo))``
   (:func:`~design.advance_surface.restore`): una rampa de relleno que sube desde la excavación hasta ``R``. Lo restaurado **se mantiene** al avanzar (la capa de un periodo nunca baja
   de la del anterior) y los frentes, de dominios disjuntos, se combinan por dominio. **Sin superficie restaurada** no hay restauración progresiva y se **avisa**
   (``res.advance_no_restored`` en ``PlanMdt.findings``; sin error ni retraso ni ángulo). El paso se anota siempre (0 m² y 0 m³ sin ella); como cada MDT se compone desde la
   partida, su área y su volumen son **acumulados** (rampa y restaurada); el **área restaurada del periodo** (las celdas que pasan a ``R`` menos las ya restauradas en los anteriores),
   la restaurada acumulada y la de la transición (m²) van en el :class:`PeriodMdt`. Con ``restored`` (una :class:`~design.advance_surface.Layer` por periodo) se pone la capa tal cual.

Lo declarado **para un periodo** compone el MDT de ese periodo y **no pasa al siguiente por sí solo** (la superficie declarada es la forma completa al final del periodo: quien la
quiere en los siguientes la declara en ellos). La composición (``design.advance_surface.compose_mdt_steps``) se acota a la caja de la ventana de los frentes más las huellas de
las superficies declaradas: fuera, el MDT es la partida **bit a bit**. **Ninguna superficie de entrada se modifica** y cada MDT es un array nuevo de solo lectura de la rejilla
entera (8 bytes por celda): con un ``sink`` cada MDT se entrega al terminar su periodo (T30 lo escribe en su temporal) y el resultado no lo guarda. Cada
:class:`PeriodMdt` lleva además el **neto** (m³) del MDT respecto de la partida, calculado aparte de los pasos.

Las superficies declaradas han de ser **de la misma rejilla** que la partida (RF-011-03; nunca se remuestrea ni se interpola, RF-011-02): :func:`read_declared` las lee de su
:class:`~reserves.surfaces.SurfaceSource` entera y rechaza **nombrándola** (``res.surfaces_mismatch``) la que no lo es; un TIN ya lo rechazó ``surfaces.surface_source``
(``res.surface_is_tin``) y una cota constante vale.

Por pasos de ≤ 0,05 s y cancelable (cerrar el generador no deja nada: no se escribe nada); mismas entradas, mismos bits. Python puro con numpy (nivel 10).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Generator, Iterator, Mapping
from dataclasses import dataclass

import numpy as np

from ..core.project.model import Progress
from ..design.advance_surface import Composition, Layer, compose_mdt_steps, restore, restored_cells
from ..gis.grid import Grid
from .advance_fronts import PlanCalibration
from .messages import ResError
from .params import PlanParam, check_value, plan_key
from .plan_lacking import lacking_error
from .plan_model import FILL_KINDS, AdvanceFinding, AdvanceJob, MdtStep, Plan
from .surfaces import BAND_ROWS, SurfaceHeader, SurfaceSource, band_reader, check_pair
from .volumes import STEP_BUDGET_S, paced, step_budget

__all__ = ["PeriodMdt", "PlanMdt", "compose", "compose_steps", "read_declared", "read_declared_steps"]

_PHASE = "advance_compose"
_TOTAL = 8


@dataclass(frozen=True, slots=True, eq=False)
class PeriodMdt:
    """El MDT de un periodo: su ``period`` (código), el ``mdt`` (la rejilla entera, float64, de solo lectura; ``None`` si el ``sink`` lo recogió), los ``steps`` anotados (los cinco
    de ``MDT_STEPS``, en su orden), el ``net_m3`` del MDT respecto de la partida y la ``box`` de lo compuesto (filas y columnas; ``None`` si el MDT es la partida). De la restauración
    progresiva (T17, RF-022-16; m², 0 sin ella): ``restored_m2`` las celdas que **llegan** a la superficie restaurada al final del periodo (acumuladas), ``restored_period_m2`` las que
    pasan a ella **en este periodo** (menos las ya restauradas en los anteriores) y ``transition_m2`` las que están a medio camino (la rampa). ``reached`` (T23, RF-022-23) son esas
    mismas celdas que llegan a la superficie restaurada, acumuladas, como máscara booleana de la **rejilla entera** y de solo lectura (``None`` sin restauración progresiva): es lo que
    necesita el cuadro «a dos estados» para pesar cada celda con la fracción exacta de cada fase, y sobrevive al ``sink`` (que quita el ``mdt``). ``restoration`` (T30, RF-022-18) son las celdas **de la
    ventana de la calibración** donde la capa de la restauración de este periodo tiene dato (las que llegan a la superficie restaurada y la rampa de transición: máscara booleana, ``None`` sin
    restauración progresiva): lo que ``design.advance_check`` cuenta como declarado para no avisar «el MDT sube sin relleno» donde sube la restauración."""

    period: str
    mdt: np.ndarray | None
    steps: tuple[MdtStep, ...]
    net_m3: float
    box: tuple[slice, slice] | None
    restored_m2: float = 0.0
    restored_period_m2: float = 0.0
    transition_m2: float = 0.0
    reached: np.ndarray | None = None
    restoration: np.ndarray | None = None


@dataclass(frozen=True, slots=True, eq=False)
class PlanMdt:
    """Los MDT de un plan: su ``plan`` (código), los de cada periodo, en el orden del plan (``periods``) y los avisos (``findings``: ``res.advance_no_restored`` si el trabajo no tiene
    superficie restaurada)."""

    plan: str
    periods: tuple[PeriodMdt, ...]
    findings: tuple[AdvanceFinding, ...] = ()

    @property
    def steps(self) -> tuple[MdtStep, ...]:
        """Todos los pasos de todos los periodos, en orden."""
        return tuple(step for period in self.periods for step in period.steps)

    def period(self, code: str) -> PeriodMdt:
        """El MDT del periodo ``code``; :class:`KeyError` si no está."""
        for item in self.periods:
            if item.period == code:
                return item
        raise KeyError(f"el plan «{self.plan}» no tiene el MDT del periodo «{code}»")


def compose_steps(job: AdvanceJob, calibration: PlanCalibration, *, restored: Mapping[str, Layer] | None = None,
                  sink: Callable[[PeriodMdt], None] | None = None, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
    """Los pasos de componer el MDT de cada periodo del plan de ``job`` con su ``calibration``, de ``budget_s`` como mucho cada uno (cancelables: cerrar el generador no deja nada);
    el último lleva el :class:`PlanMdt` en ``result``. La restauración progresiva (RF-022-16) sale de ``job.restored`` y del retraso y el ángulo del plan; ``restored`` da, en cambio y
    por código de periodo, la capa de la restauración (:class:`~design.advance_surface.Layer` de paso ``restoration``) ya hecha, que se pone tal cual. Con ``sink``, cada
    :class:`PeriodMdt` se entrega (con su ``mdt``) al terminar su periodo y el resultado no lo guarda.

    Rechaza **al llamar**: ``ResError`` ``res.advance_param_missing`` (con su clave) si hay superficie restaurada y al plan le falta el retraso o el ángulo, y
    :class:`~core.params.ParamError` si están fuera de su rango; ``TypeError`` o ``ValueError`` (errores del programa) si ``calibration`` no es la de este trabajo, si ``restored``
    nombra un periodo que no existe o una capa que no es de la restauración, o si un relleno es de un periodo que el plan no tiene."""
    if not isinstance(job, AdvanceJob):
        raise TypeError(f"se compone con un AdvanceJob, no {job!r}")
    if not isinstance(calibration, PlanCalibration):
        raise TypeError(f"la calibración es una PlanCalibration, no {calibration!r}")
    plan = job.plan
    if calibration.plan != plan.code:
        raise ValueError(f"la calibración es del plan «{calibration.plan}», no del «{plan.code}»")
    codes = [period.code for period in plan.periods]
    if calibration.window is not None and len(calibration.excavations) != len(codes):
        raise ValueError(f"la calibración da {len(calibration.excavations)} excavaciones y el plan tiene {len(codes)} periodos")
    for fill in plan.fills:
        if fill.period not in codes:
            raise ValueError(f"el relleno «{fill.shown}» es del periodo «{fill.period}», que el plan «{plan.code}» no tiene")
    extra: dict[str, Layer] = dict(restored or {})
    derive = restored is None and job.restored is not None
    progressive = _restoration_params(plan) if derive else None
    for code, layer in extra.items():
        if code not in codes:
            raise ValueError(f"la restauración nombra el periodo «{code}», que el plan «{plan.code}» no tiene")
        if not isinstance(layer, Layer) or layer.step != "restoration":
            raise ValueError(f"la capa de la restauración del periodo «{code}» es una Layer del paso «restoration», no {layer!r}")
    budget = step_budget(budget_s)
    return _progress(_work(job, calibration, extra, sink, progressive, restored is None and job.restored is None), budget, "MDT de los avances compuestos")


def compose(job: AdvanceJob, calibration: PlanCalibration, *, restored: Mapping[str, Layer] | None = None,
            sink: Callable[[PeriodMdt], None] | None = None) -> PlanMdt:
    """:func:`compose_steps` de una vez: el :class:`PlanMdt`. Mismos rechazos."""
    last: Progress | None = None
    for last in compose_steps(job, calibration, restored=restored, sink=sink):
        pass
    if last is None or not isinstance(last.result, PlanMdt):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("la composición no dio resultado")
    return last.result


def _layers(job: AdvanceJob, calibration: PlanCalibration, index: int, restored: Mapping[str, Layer]) -> list[Layer]:
    """Las capas del periodo ``index``: su excavación, los rellenos y las escombreras declarados para él y su restauración."""
    period = job.plan.periods[index]
    layers: list[Layer] = []
    if calibration.window is not None:
        rows, cols = calibration.window
        layers.append(Layer("excavation", f"Excavación del periodo «{period.shown}»", calibration.excavations[index], rows, cols))
    for kind in FILL_KINDS:
        for fill in job.plan.fills:
            if fill.period == period.code and fill.kind == kind:
                label = fill.shown if not fill.surface.strip() or fill.surface == fill.shown else f"{fill.shown} ({fill.surface})"
                layers.append(Layer(kind, label, job.fill_input(fill.code).surface))
    if period.code in restored:
        layers.append(restored[period.code])
    return layers


def _restoration_params(plan: Plan) -> tuple[float, float]:
    """El retraso (m) y el ángulo de transición (°) del plan, que **no tienen valor por defecto** (D-7): ``res.advance_param_missing`` con la clave que falta y
    :class:`~core.params.ParamError` si no están en su rango."""
    values = []
    for param, value in ((PlanParam.RESTORE_LAG, plan.restore_lag_m), (PlanParam.RESTORE_ANGLE, plan.restore_angle_deg)):
        key = plan_key(plan.code, param)
        if value is None:
            raise lacking_error(plan, (key,))
        check_value(key, value)
        values.append(float(value))
    return values[0], values[1]


def _coordinate(calibration: PlanCalibration, period: str, shape: tuple[int, ...], window: tuple[slice, slice]) -> np.ndarray:
    """La distancia a la cresta de su frente, ``u = d − s`` (m), al final de ``period`` en la ventana de la calibración (``NaN`` fuera de todo dominio y donde el camino no llega).
    Cada frente pone la suya en su dominio (disjuntos, P-9)."""
    found = np.full(shape, np.nan)
    rows, cols = window
    for item in calibration.coordinates:
        position = calibration.result(item.front, period).position_m
        inner = (slice(item.window[0].start - rows.start, item.window[0].stop - rows.start), slice(item.window[1].start - cols.start, item.window[1].stop - cols.start))
        part = found[inner]
        part[item.domain] = position - item.s[item.domain]
    return found


def _work(job: AdvanceJob, calibration: PlanCalibration, restored: Mapping[str, Layer], sink: Callable[[PeriodMdt], None] | None,
          progressive: tuple[float, float] | None = None, warn: bool = False) -> Generator[str, None, PlanMdt]:
    cell = job.grid.cell_area
    kept: list[PeriodMdt] = []
    window = calibration.window
    before: np.ndarray | None = None
    reached_before = 0
    for index, period in enumerate(job.plan.periods):
        message = f"Componiendo el MDT del periodo «{period.shown}»…"
        layers = _layers(job, calibration, index, restored)
        areas = (0.0, 0.0, 0.0)
        mask: np.ndarray | None = None
        layer_mask: np.ndarray | None = None
        if progressive is not None and window is not None and job.restored is not None:
            rows, cols = window
            excavated = calibration.excavations[index]
            target = job.restored[rows, cols]
            u_crest = _coordinate(calibration, period.code, excavated.shape, window)
            now = restore(excavated, job.start[rows, cols], target, u_crest, progressive[0], progressive[1], job.min_thickness_m, previous=before)
            yield message
            reached = restored_cells(now, target)
            count = int(np.count_nonzero(reached))
            areas = (count * cell, (count - reached_before) * cell, float(np.count_nonzero(np.isfinite(now) & ~reached)) * cell)
            reached_before, before = count, now
            mask = np.zeros(job.grid.shape, dtype=bool)
            mask[rows, cols] = reached
            mask.flags.writeable = False
            layer_mask = np.isfinite(now)
            layer_mask.flags.writeable = False
            layers.append(Layer("restoration", f"Restauración del periodo «{period.shown}»", now, rows, cols))
        steps = compose_mdt_steps(job.start, layers, cell_m2=cell)
        composition: Composition
        try:
            while True:
                next(steps)
                yield message
        except StopIteration as stop:
            composition = stop.value
        finally:
            steps.close()
        item = PeriodMdt(period.code, composition.mdt, tuple(MdtStep(period.code, note.step, note.area_m2, note.volume_m3) for note in composition.notes),
                         composition.net_m3, composition.box, *areas, mask, layer_mask)
        del composition  # el MDT lo lleva ``item`` (o el ``sink``): no se retiene una copia más hasta el periodo siguiente
        if sink is not None:
            sink(item)
            item = dataclasses.replace(item, mdt=None)
        kept.append(item)
    findings = (AdvanceFinding("res.advance_no_restored", "", values={"value": job.plan.shown}),) if warn else ()
    return PlanMdt(job.plan.code, tuple(kept), findings)


def _progress(work: Generator[str, None, PlanMdt], budget_s: float, finished: str) -> Iterator[Progress]:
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
            yield Progress(_PHASE, done, max(_TOTAL, done + 1), message)
    finally:
        steps.close()
    yield Progress(_PHASE, done + 1, done + 1, finished, result=result)


# --- Las superficies declaradas (de la misma rejilla) -------------------------------------------------------------------------


def read_declared_steps(source: SurfaceSource, reference: SurfaceHeader | SurfaceSource, grid: Grid) -> Generator[None, None, np.ndarray]:
    """Los pasos de leer una superficie declarada (un relleno o una escombrera) ``source`` en la rejilla ``grid`` del proyecto, **tal como está** (sin remuestrear ni interpolar;
    ``NaN`` sin dato): una banda por paso, cancelable. ``reference`` es la superficie con que ha de casar (la de partida: su cabecera). Devuelve el array de la rejilla entera, de solo
    lectura; una cota constante es esa cota en toda la rejilla.

    Es ``res.surfaces_mismatch`` (``ResError``, **al llamar**, nombrando las dos superficies, la diferencia y la orden que la lleva a la rejilla del proyecto) si ``source`` no es de la
    misma rejilla, el mismo CRS y el mismo datum vertical que ``reference`` (RF-011-03), y ``res.surfaces_no_grid`` si las dos son cotas constantes."""
    check_pair(reference, source)
    if source.grid is not None and not source.grid.same_geometry(grid):
        raise ValueError(f"«{source.name}» no está en la rejilla de lectura: compruébelo con check_pair")
    return _read(source, grid)


def _read(source: SurfaceSource, grid: Grid) -> Generator[None, None, np.ndarray]:
    found = np.empty(grid.shape, dtype=np.float64)
    reader = band_reader(source, grid, rows=BAND_ROWS)
    try:
        for top, band in reader:
            found[top:top + BAND_ROWS] = band
            yield
    finally:
        reader.close()
    found.flags.writeable = False
    return found


def read_declared(source: SurfaceSource, reference: SurfaceHeader | SurfaceSource, grid: Grid) -> np.ndarray:
    """:func:`read_declared_steps` de una vez: la superficie entera, de solo lectura. Mismos rechazos."""
    steps = read_declared_steps(source, reference, grid)
    try:
        while True:
            next(steps)
    except StopIteration as stop:
        return stop.value  # type: ignore[no-any-return]
