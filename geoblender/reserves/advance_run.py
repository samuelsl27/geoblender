# SPDX-License-Identifier: GPL-3.0-or-later
"""Calcular el plan de avances por pasos, con progreso por periodo y frente y cancelación, **sin escribir nada en el proyecto** (spec 022, T30; HU-022-2; RF-022-12 a 24 y RF-022-29; plan 022 §5.3.2 y
§5.4 A8 a A14; ADR-0034).

El homólogo, para los avances, de ``phases_store.calculate_steps`` (T26): con lo que prepara :func:`~reserves.advance_store.prepare_advances` (T29), :func:`advance_calculate_steps` **encadena** el motor
de T14 a T25 en este orden y deja al final un :class:`AdvanceCalculation` en memoria (el último ``Progress`` lo lleva en ``result``) que «Crear» (T31) pone en el proyecto en una transacción:

1. **Calibrar** (T14 y T15, :func:`~reserves.advance_fronts.calibrate_plan_steps`): la posición de cada frente en cada periodo, lo alcanzado y el objetivo. Los mensajes dicen **el periodo y el frente**
   («Calibrando el frente «F1» en el periodo «A2»…»). **Un frente que no llega a su objetivo (agota su dominio, un salto de banco, falta de densidad o de columna: RF-022-13) no es un error del
   programa**: el cálculo termina con un :class:`AdvanceCalculation` que **no se puede crear** (``creatable`` falso, ``reason`` con la causa) y sin nada más: ni se crea el plan ni se reparte la diferencia
   en otro periodo o frente. Con el aviso ``res.advance_domain_unreachable`` de lo que un frente por distancia no alcanza (los m² del dominio sin camino desde su arranque, los mismos que mide
   ``KernelEvaluator.unreachable_m2``: salen de su coordenada, ``NaN`` donde el camino no llega).
2. **Escribir cada excavación** ``E[k]`` como GeoTIFF temporal con su hash y **cubicar cada avance** con la 011 (T22, :func:`~reserves.advance_figures.cubicate_steps`: son las mismas rejillas que
   guardará «Crear»).
3. **Toneladas, capacidad y déficit con K** (T18 y T25, :func:`~reserves.advance_tonnage.advance_tonnage_steps`: **una sola** ``capacity_report``): el aviso de capacidad (``res.advance_capacity_deficit``,
   ``res.advance_no_capacity``) sale en el progreso **antes de componer ninguna topografía** y **no impide crear**. *Decisión de T30:* las toneladas se pesan aquí (sin MDT que las espere: salen de las
   mismas filas de la cubicación, bit a bit) para que el aviso salga antes de componer; el resultado es el mismo que pesarlas al final.
4. **Componer el MDT de cada periodo** (T16 y T17, :func:`~reserves.advance_compose.compose_steps` con ``sink``): cada MDT se recibe al terminar su periodo y **no se guarda**: se escribe a su GeoTIFF
   temporal (``res_mdt_`` de «Crear»), se miden sus **áreas «a dos estados»** (T23, con los pesos exactos de las fases, calculados una vez) y se **comprueba** (T19), y se suelta: **nunca hay más de un MDT
   en memoria** (cada uno ocupa 8 bytes por celda).
5. **Las comprobaciones** (T19, :func:`design.advance_check.check_steps`): la excavación fuera de lugar, el MDT que sube sin relleno declarado, las paredes y las bermas estrechas, con las cotas reales; cada
   uno pasa a :class:`~reserves.plan_model.AdvanceFinding` (:func:`advance_finding`) con **el avance, el frente** (el de cuyo dominio es la celda más desfavorable; ``""`` si ninguno), el lugar, el área, el
   volumen y la diferencia. **Los de la accesibilidad de la 017** (T20 y T51: ``bench_unreached`` y ``curve_on_fill``, RF-022-21) **se piden cuando lo preparado trae la accesibilidad de las pistas del MDT de
   ese avance** (:attr:`~reserves.advance_store.PreparedAdvances.access`, que lee del proyecto :mod:`reserves.advance_access`: las pistas grabadas sobre el MDT con «el MDT con pistas» de ``advance_tail``, su
   accesibilidad al día y el medio ancho de su calzada): lo alcanzable pasa a ``check_steps`` (``reachable``: los bancos sin tramo de berma comunicado) y, por cada medio ancho de calzada, las pistas a
   ``turn_curves_steps`` con el relleno y la escombrera **del avance y de los anteriores** (:func:`design.advance_check.raised_cells` de cada superficie declarada, acumulado) y el radio de revuelta del plan
   (``turn_radius_m``: sin él, sin valor por defecto, no se comprueban las curvas). Sin pistas o sin accesibilidad en un periodo (o sin proyecto: la reproducción congelada, ``PreparedAdvances.access`` vacío),
   ninguno de los dos: lo que no se puede comprobar no se inventa. **No se escriben** en ``res_afn_`` (:data:`~reserves.advance_create.ACCESS_FINDINGS`): las pistas se apoyan en el MDT que escribe esta
   operación, así que no pueden ser entradas suyas. Lo declarado de un periodo (sus rellenos y escombreras y las celdas de la capa de la restauración, ``PeriodMdt.restoration``) no es «un MDT que sube sin
   relleno»; nada se corrige. **Una berma de menos de tres celdas no se comprueba** (``design.advance_check.berm_unchecked``): el cálculo lo dice con **un** aviso por frente, ``res.advance_berm_unchecked``
   (:func:`unchecked_berms`, A-5), de todo el plan y no de cada banco ni de cada periodo.
6. **Los momentos** (T24, :func:`~reserves.advance_figures.moments_steps`): Σ avances contra la cubicación directa de cada fase y del total con ``res.stages_tolerance_pct`` (de lo preparado), y el
   aviso ``res.advance_stages_diff`` de la fase cuya diferencia pasa de la tolerancia. Nada se ajusta.

**Sin escribir en el proyecto y sin dejar nada si se cancela o falla** (RF-022-29, RF-011-25): los temporales (cada ``E[k]`` y cada MDT con su hash) van a ``directory`` (la carpeta que da quien llama, p. ej.
la de preparación de «Crear»; sin ella, una carpeta nueva del sistema que este módulo crea y borra) y **cerrar el generador en cualquier punto** (Esc) o un fallo los borran todos; al terminar son del
:class:`AdvanceCalculation` hasta que se ponen en su sitio o se llama a :meth:`AdvanceCalculation.discard`. Cada paso dura ≤ 0,05 s (``volumes.paced``: lo que no son unidades pequeñas se
parte) y el progreso es una barra de 0 a 100 que solo avanza. Mismas entradas, mismos bits; las entradas del trabajo no se modifican. Python puro con numpy (nivel 10).
"""

from __future__ import annotations

import math
import shutil
import tempfile
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from ..core.i18n import format_number
from ..core.project.model import Progress
from ..design.advance_check import MIN_BERM_CELLS, CheckFinding, berm_unchecked, check_steps, raised_cells, turn_curves_steps
from ..gis.raster import Raster
from .advance_compose import PeriodMdt, PlanMdt, compose_steps
from .advance_figures import (
    AdvanceAreas,
    AdvanceFigures,
    AdvanceMoments,
    CapacityReport,
    FillCapacity,
    PeriodAreas,
    cubicate_steps,
    fill_capacity,
    moments_steps,
    period_areas,
    phase_fronts,
    phase_weights_steps,
    temporary_paths,
    write_surface_steps,
)
from .advance_fronts import PlanCalibration, calibrate_plan_steps
from .advance_store import PreparedAdvances
from .advance_tonnage import AdvanceTonnage, advance_tonnage_steps, volume_rows
from .messages import Fixed, ResError, render
from .phases_model import place_text
from .plan_model import AdvanceFinding, AdvanceGrid, AdvanceJob, AdvanceOutcome, Period, PeriodAccess
from .tonnage import ALL_DOMAINS
from .volumes import START, STEP_BUDGET_S, paced, step_budget

if TYPE_CHECKING:  # solo el tipo del aviso de la 031: la 022 no importa el balance
    from .balance_advance_warning import AdvanceBalanceWarning

__all__ = ["AdvanceCalculation", "advance_calculate", "advance_calculate_steps", "advance_finding", "unchecked_berms"]

_TOTAL = 100
"""La barra de estado: de 0 a 100 (la calibración, la cubicación, la composición y lo que se hace con cada MDT, los momentos)."""
_CALIBRATE = (0, 24)
_FIGURES = (24, 20)
_TONNAGE = (44, 4)
_WEIGHTS = (48, 3)
_PERIODS = (51, 38)
_MOMENTS = (89, 10)
_STEM = "adv"
_EXCAVATION, _SURFACE = "excavation", "surface"
_CHECK_CODES: Mapping[str, str] = {
    "dig_outside": "res.advance_dig_outside",
    "mdt_rises": "res.advance_mdt_rises",
    "wall": "res.advance_wall",
    "berm_narrow": "res.advance_berm_narrow",
    "bench_unreached": "res.advance_bench_no_access",
    "curve_on_fill": "res.advance_turn_on_fill",
}
"""El aviso de cada tipo de hallazgo de ``design.advance_check`` (los cuatro de T19 y los dos de la accesibilidad de T20)."""


# --- Lo que da -----------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class AdvanceCalculation:
    """El resultado de «Calcular» (en memoria; nada se escribió en el proyecto): ``prepared`` (lo que se calculó), el ``outcome`` (:class:`~reserves.plan_model.AdvanceOutcome`: las fechas, los avances de cada
    frente y periodo con su posición, lo alcanzado, el objetivo y la diferencia, los pasos del MDT, las rejillas temporales —cada excavación y cada MDT con su hash— y todos los hallazgos con su avance y
    su lugar; ``None`` si no se puede crear), la ``calibration`` (con lo que necesitan las capas de «Crear»: las excavaciones y las coordenadas), las cifras de cada avance (``figures``), la capacidad
    y las toneladas (``capacity``, ``tonnage``: ``None`` sin columna de materiales), las ``areas`` «a dos estados», los MDT de cada periodo sin su rejilla (``mdt``: los pasos, el neto y lo restaurado),
    los ``moments`` y la ``reason`` por la que **no se puede crear** (un rechazo de la calibración, RF-022-13; ``None`` si se puede). Los temporales (``temporaries``) y, si la creó este cálculo, su
    ``folder`` son suyos hasta :meth:`discard`.

    ``dumps`` (spec 031, T39; RF-031-16): lo que dicen de estos avances **propuestos** los planes del balance de tierras que leen este plan —el aviso de que un periodo no cabe, con el periodo y el déficit
    acumulado— (:class:`~reserves.balance_advance_warning.AdvanceBalanceWarning`); lo pone la orden «Calcular» (que lee el proyecto) tras el cálculo y **vacío** sin destinos o sin planes del balance que lo lean
    (la 022 es la de siempre). No es un hallazgo del cálculo (``outcome.findings``, lo que escribe «Crear»): es un aviso del resumen y no impide crear."""

    prepared: PreparedAdvances
    outcome: AdvanceOutcome | None = None
    calibration: PlanCalibration | None = None
    figures: AdvanceFigures | None = None
    capacity: CapacityReport | None = None
    tonnage: AdvanceTonnage | None = None
    areas: AdvanceAreas | None = None
    mdt: PlanMdt | None = None
    moments: AdvanceMoments | None = None
    reason: ResError | None = None
    temporaries: tuple[Path, ...] = ()
    folder: Path | None = None
    owns_folder: bool = False
    dumps: tuple[AdvanceBalanceWarning, ...] = ()

    @property
    def creatable(self) -> bool:
        """Si se puede crear el plan (RF-022-13): hay resultado y ningún frente dejó de llegar a su objetivo. Un aviso (de capacidad, de un hallazgo, de una restauración que falta) **no lo impide**."""
        return self.reason is None and self.outcome is not None

    @property
    def findings(self) -> tuple[AdvanceFinding, ...]:
        """Todos los hallazgos y avisos del cálculo, por orden (los de preparar, lo que un frente no alcanza, lo fijado y recortado, la capacidad, las comprobaciones de cada avance y los momentos)."""
        return () if self.outcome is None else self.outcome.findings

    def reason_text(self, language: str = "es") -> str:
        """La causa de que no se pueda crear (el frente, el periodo, lo alcanzable y el objetivo) en ``language``; vacía si se puede."""
        if self.reason is None:
            return ""
        return render(self.reason.code, language=language, **self.reason.values)

    def discard(self) -> None:
        """Borra los temporales (y la carpeta, si este cálculo la creó): lo que se hace si no se crea el plan. Se puede llamar más de una vez."""
        for path in self.temporaries:
            _unlink(path)
        if self.owns_folder and self.folder is not None:
            shutil.rmtree(self.folder, ignore_errors=True)


def _unlink(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


# --- Los hallazgos de las comprobaciones ---------------------------------------------------------------------------------------------------


def _need(item: CheckFinding, name: str) -> float:
    found = getattr(item, name)
    if found is None:
        raise ValueError(f"el hallazgo «{item.kind}» no trae «{name}»")
    return float(found)


def advance_finding(item: CheckFinding, period: Period, front: str, *, face_tolerance_deg: float) -> AdvanceFinding:
    """Un hallazgo geométrico de ``design.advance_check`` (``item``) como el aviso ``res.advance_*`` del avance ``period`` y del frente ``front`` (su código; ``""`` si la celda no es del dominio de ninguno): el
    lugar en absolutas (float64), el área, la longitud, el volumen y la diferencia máxima que tenga y los marcadores de su texto. ``face_tolerance_deg`` es la tolerancia de cara de la 013 (el límite de
    una pared es la cara del perfil **más** esa tolerancia: el texto da la cara). Un tipo que no es de ``design.advance_check`` o un valor que le falta son errores del programa."""
    code = _CHECK_CODES.get(item.kind)
    if code is None:
        raise ValueError(f"no hay aviso para un hallazgo de tipo «{item.kind}»")
    x, y = item.place
    shown: dict[str, object] = {"advance": period.shown, "place": place_text(x, y)}
    if item.kind in ("dig_outside", "mdt_rises"):
        shown.update(value=Fixed(item.area_m2, 2), volume=Fixed(_need(item, "volume_m3"), 1), diff=Fixed(_need(item, "max_diff_m"), 2))  # T53: el formato de cada magnitud (UI-07), en el idioma pedido
    elif item.kind == "wall":
        shown.update(value=format_number(_need(item, "value"), 1), face=format_number(_need(item, "limit") - float(face_tolerance_deg), 1))
    elif item.kind == "berm_narrow":
        shown.update(value=format_number(_need(item, "value"), 2), berm=format_number(_need(item, "limit"), 2), elevation=format_number(_need(item, "level_m"), 2))
    elif item.kind == "bench_unreached":
        shown.update(value=format_number(_need(item, "level_m"), 2))
    else:  # curve_on_fill
        shown.update(value=format_number(_need(item, "value"), 2), radius=format_number(_need(item, "limit"), 2))
    return AdvanceFinding(code, period.code, front, (float(x), float(y)), area_m2=item.area_m2, length_m=item.length_m, volume_m3=item.volume_m3, max_diff_m=item.max_diff_m, values=shown)


def _checked(first: Generator[None, None, tuple[CheckFinding, ...]], later: Sequence[Generator[None, None, tuple[CheckFinding, ...]]]
             ) -> Generator[None, None, tuple[CheckFinding, ...]]:
    """Las unidades de ``first`` (las comprobaciones de :func:`design.advance_check.check_steps`) y, detrás, las de cada una de ``later`` (las curvas de revuelta de T51), con los hallazgos de todas en ese
    orden; cerrarlo cierra a todas."""
    found: list[CheckFinding] = []
    try:
        found.extend((yield from first))
        for work in later:
            found.extend((yield from work))
    finally:
        first.close()
        for work in later:
            work.close()
    return tuple(found)


def _curves(access: PeriodAccess, fill: np.ndarray, grid: Any, turn_radius_m: float | None, budget: float) -> list[Generator[None, None, tuple[CheckFinding, ...]]]:
    """Las comprobaciones de las curvas de revuelta sobre relleno del avance de ``access`` (RF-022-21, D-18), una por grupo de pistas con el mismo medio ancho de calzada, sobre el relleno y la
    escombrera ``fill`` (los del avance y los de los anteriores); ninguna si el plan no tiene radio de revuelta (sin valor por defecto, D-7) o el avance no tiene pistas."""
    if turn_radius_m is None:
        return []
    return [turn_curves_steps(group.axes, fill, west_m=grid.west, north_m=grid.north, cell_m=grid.dx, turn_radius_m=turn_radius_m, half_width_m=group.half_width_m, budget_s=budget)
            for group in access.roads if group.axes]


def unchecked_berms(job: AdvanceJob) -> tuple[AdvanceFinding, ...]:
    """El aviso ``res.advance_berm_unchecked`` de cada frente cuya berma del perfil mide menos de tres celdas (RF-022-19, A-5): la comprobación de bermas estrechas
    (``design.advance_check``) no se ejecuta con ella (``berm_unchecked``, el mismo criterio) y, sin este aviso, no habría constancia de que quedó sin comprobar. **Uno por frente**, de todo el plan (la
    berma y la celda no cambian de un periodo a otro ni de un banco a otro) y sin lugar; nunca impide crear. Sin berma (0) no hay nada que avisar."""
    cell = job.grid.dx
    found: list[AdvanceFinding] = []
    for item in job.fronts:
        berm = item.profile.berm_m
        if not berm_unchecked(berm, cell):
            continue
        fine = math.floor(berm / MIN_BERM_CELLS * 100.0) / 100.0  # la mayor celda (con dos decimales) con que la berma mide tres celdas
        found.append(AdvanceFinding("res.advance_berm_unchecked", "", item.front, values={"front": job.plan.front(item.front).shown, "value": Fixed(berm, 2), "cell": Fixed(cell, 2),
                                                                                         "fine": Fixed(fine, 2)}))
    return tuple(found)


def _front_of(calibration: PlanCalibration, cell: tuple[int, int]) -> str:
    """El código del frente de cuyo dominio es la celda ``(fila, columna)`` de la rejilla (el primero del plan si la tocan dos); ``""`` si de ninguno."""
    row, col = cell
    for item in calibration.coordinates:
        rows, cols = item.window
        if rows.start <= row < rows.stop and cols.start <= col < cols.stop and bool(item.domain[row - rows.start, col - cols.start]):
            return item.front
    return ""


def _unreachable(job: AdvanceJob, calibration: PlanCalibration) -> tuple[AdvanceFinding, ...]:
    """El aviso ``res.advance_domain_unreachable`` de cada frente por distancia con dominio que el camino desde su arranque no alcanza: sus m² (los de ``KernelEvaluator.unreachable_m2``: las celdas
    del dominio donde su coordenada es ``NaN``) y su centro."""
    found: list[AdvanceFinding] = []
    grid = job.grid
    for item in calibration.coordinates:
        spec = job.plan.front(item.front)
        if spec.mode != "distance":
            continue
        lost = item.domain & np.isnan(item.s)
        count = int(np.count_nonzero(lost))
        if count == 0:
            continue
        rows, cols = np.nonzero(lost)
        east = grid.west + (float(cols.mean()) + item.window[1].start + 0.5) * grid.dx
        north = grid.north - (float(rows.mean()) + item.window[0].start + 0.5) * grid.dy
        area = float(count) * grid.dx * grid.dy
        found.append(AdvanceFinding("res.advance_domain_unreachable", "", item.front, (east, north), area_m2=area, values={"value": format_number(area, 0), "front": spec.shown}))
    return tuple(found)


# --- La barra y los pasos ------------------------------------------------------------------------------------------------------------------


class _Bar:
    """La barra de estado de 0 a :data:`_TOTAL`: solo avanza y nunca llega al total antes del último paso."""

    def __init__(self) -> None:
        self.top = 0

    def at(self, phase: str, value: float, message: str) -> Progress:
        self.top = max(self.top, min(int(value), _TOTAL - 1))
        return Progress(phase, self.top, _TOTAL, message)


def _relay(steps: Iterator[Progress], bar: _Bar, phase: str, stage: tuple[int, int], title: str) -> Generator[Progress, None, Any]:
    """Los pasos de ``steps`` (de una etapa del motor) reescritos en la barra de la etapa ``(desde, ancho)``, con un primer paso que **abre la etapa** (``title``: así toda etapa da al menos uno, aunque su
    trabajo quepa en un paso); devuelve el ``result`` de su último paso. Cerrarlo cierra ``steps``."""
    start, width = stage
    last: Progress | None = None
    try:
        yield bar.at(phase, start, title)
        for last in steps:
            if last.result is None:
                fraction = min(last.done, max(last.total, 1)) / max(last.total, 1)
                yield bar.at(phase, start + width * fraction, last.message)
    finally:
        close = getattr(steps, "close", None)
        if close is not None:
            close()
    if last is None:  # inalcanzable: cada etapa da al menos un paso
        raise RuntimeError("una etapa del cálculo no dio ningún paso")
    return last.result


def _messages(work: Generator[None, None, Any], message: str) -> Generator[str, None, Any]:
    """Las unidades de ``work`` (que no dicen nada) con su ``message``; devuelve lo que devuelve ``work`` y cerrarlo lo cierra."""
    with closing(work):
        while True:
            try:
                next(work)
            except StopIteration as stop:
                return stop.value
            yield message


def _marks(work: Generator[str, None, Any], bar: _Bar, phase: str, value: float) -> Generator[Progress, None, Any]:
    """Los pasos de ``work`` (cada uno, un mensaje) como pasos de la barra en ``value``; devuelve lo que devuelve ``work``."""
    with closing(work):
        while True:
            try:
                message = next(work)
            except StopIteration as stop:
                return stop.value
            yield bar.at(phase, value, message)


def _profile(job: AdvanceJob, calibration: PlanCalibration) -> tuple[float, float, Any, Any]:
    """La altura, el ancla, la berma y la cara del perfil de los frentes: **números** si todos coinciden y, si no, un mapa por celda con el de cada frente en su dominio y el del primero fuera de
    todos (los cosidos de lo declarado y de la restauración se miden con una cara)."""
    first = job.fronts[0].profile
    berm: Any = first.berm_m
    face: Any = first.face_deg
    if any(item.profile.berm_m != first.berm_m for item in job.fronts):
        berm = np.full(job.grid.shape, first.berm_m)
    if any(item.profile.face_deg != first.face_deg for item in job.fronts):
        face = np.full(job.grid.shape, first.face_deg)
    for item in calibration.coordinates:
        rows, cols = item.window
        profile = job.front_input(item.front).profile
        if isinstance(berm, np.ndarray):
            berm[rows, cols][item.domain] = profile.berm_m
        if isinstance(face, np.ndarray):
            face[rows, cols][item.domain] = profile.face_deg
    return first.height_m, first.anchor_m, berm, face


def _domains(job: AdvanceJob, calibration: PlanCalibration) -> tuple[np.ndarray, np.ndarray]:
    """El dominio de todos los frentes (booleana de la rejilla entera) y su superficie final combinada (la de cada frente en su dominio, ``NaN`` fuera; donde dos se tocan, la menor)."""
    shape = job.grid.shape
    domain = np.zeros(shape, dtype=bool)
    final = np.full(shape, np.nan)
    for item in calibration.coordinates:
        rows, cols = item.window
        domain[rows, cols] |= item.domain
        own = np.where(item.domain, job.front_input(item.front).final[rows, cols], np.nan)
        final[rows, cols] = np.fmin(final[rows, cols], own)
    return domain, final


# --- El cálculo ----------------------------------------------------------------------------------------------------------------------------


def advance_calculate_steps(prepared: PreparedAdvances, *, budget_s: float = STEP_BUDGET_S, directory: Path | str | None = None, with_tonnage: bool = True) -> Iterator[Progress]:
    """Los pasos del cálculo de ``prepared`` (véase el módulo), de ``budget_s`` como mucho cada uno; el último ``Progress`` (hecho = total) lleva el :class:`AdvanceCalculation`. **Sin escribir nada en el
    proyecto**: lo temporal va a ``directory`` (sin ella, una carpeta nueva del sistema) y cerrar el generador a mitad (Esc), o un fallo, lo borran todo. Los rechazos para el usuario de la calibración
    (RF-022-13) no se lanzan: terminan el cálculo con ``creatable`` falso y su causa; lo demás (un rechazo de la 011 al cubicar, un error del programa) sale al avanzar. ``with_tonnage`` falso (T32: **la
    reproducción**, que no tiene los K —no son parámetros de ``res.advances``, P-8— y no los necesita) se salta el paso 3: no hay toneladas ni capacidad ni sus avisos, y todo lo demás sale igual. Al llamar, sin calcular nada,
    :class:`TypeError` y :class:`ValueError` (errores del programa) si lo preparado no lo es, el presupuesto no es positivo o las celdas no son cuadradas."""
    if not isinstance(prepared, PreparedAdvances):
        raise TypeError(f"lo preparado es un PreparedAdvances, no {prepared!r}")
    budget = step_budget(budget_s)
    if START not in prepared.sources:
        raise ValueError("lo preparado no trae la superficie de partida como fuente: sin ella no se sabe el CRS ni el datum vertical de lo que se escribe")
    grid = prepared.job.grid
    if abs(grid.dx - grid.dy) > 1e-9 * max(grid.dx, grid.dy):
        raise ValueError(f"las comprobaciones piden celdas cuadradas, no de {grid.dx} × {grid.dy} m")
    return _run(prepared, budget, None if directory is None else Path(directory), with_tonnage)


def advance_calculate(prepared: PreparedAdvances, *, directory: Path | str | None = None) -> AdvanceCalculation:
    """:func:`advance_calculate_steps` de una vez: el :class:`AdvanceCalculation`."""
    last: Progress | None = None
    for last in advance_calculate_steps(prepared, directory=directory):
        pass
    if last is None or not isinstance(last.result, AdvanceCalculation):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("el cálculo no dio un resultado")
    return last.result


def _run(prepared: PreparedAdvances, budget: float, directory: Path | None, with_tonnage: bool = True) -> Generator[Progress, None, None]:
    job = prepared.job
    plan = job.plan
    header = prepared.sources[START].header
    crs, vertical = header.crs, header.vertical
    bar = _Bar()
    kept: list[Path] = []
    folder: Path | None = None
    made = False
    finished = False
    try:
        # 1 · calibrar
        try:
            calibration: PlanCalibration = yield from _relay(calibrate_plan_steps(job, budget_s=budget), bar, "advance_calibrate", _CALIBRATE, "Calibrando los frentes…")
        except ResError as error:  # RF-022-13: lo dice y no se crea nada
            finished = True
            blocked = AdvanceCalculation(prepared, reason=error)
            yield Progress("advance_done", _TOTAL, _TOTAL, f"No se puede crear el plan: {error.text}", result=blocked)
            return
        unreachable = (*_unreachable(job, calibration), *unchecked_berms(job))  # los avisos de lo que no se pudo medir o comprobar (A9 bis, A-5): antes de calcular nada más
        # 2 · escribir cada excavación y cubicar cada avance con la 011
        made = directory is None
        folder = Path(tempfile.mkdtemp(prefix="gb-adv-")) if directory is None else directory
        folder.mkdir(parents=True, exist_ok=True)
        paths = temporary_paths(folder, stem=_STEM)
        figures: AdvanceFigures = yield from _relay(
            cubicate_steps(job, calibration, crs=crs, vertical=vertical, grid_paths=paths, sources=dict(prepared.sources), budget_s=budget), bar, "advance_figures", _FIGURES, "Escribiendo y cubicando las excavaciones…")
        kept.extend(item.path for item in figures.grids)
        # 3 · toneladas, capacidad y déficit con K; el aviso, antes de componer nada
        tonnage: AdvanceTonnage | None = None
        capacity: CapacityReport | None = None
        if with_tonnage and job.column is not None and figures.tables:
            capacities: list[FillCapacity] = []
            for fill in plan.fills:
                yield bar.at("advance_tonnage", _TONNAGE[0], f"Capacidad de «{fill.shown}»…")
                capacities.append(FillCapacity(fill.code, fill.shown, fill.kind, fill.period, fill_capacity(job.fill_input(fill.code).surface, job.start, job.grid.cell_area)))
            names = {item.code: item.shown for item in plan.periods}
            tonnage = yield from _relay(advance_tonnage_steps(volume_rows(figures), job.column, job.params, capacities, plan=plan.code, period_names=names, budget_s=budget),
                                        bar, "advance_tonnage", _TONNAGE, "Pesando los avances y midiendo la capacidad…")
            assert tonnage is not None
            capacity = tonnage.capacity
            for item in capacity.findings:
                yield bar.at("advance_capacity", _TONNAGE[0] + _TONNAGE[1] - 1, f"Aviso: {item.text()}")
        # 4 · los pesos de las fases (una vez), el MDT de cada periodo y lo que se hace con él
        weights = yield from _relay(phase_weights_steps(job, budget_s=budget), bar, "advance_weights", _WEIGHTS, "Pesos de las fases…")
        domain, final = _domains(job, calibration)
        height, anchor, berm, face = _profile(job, calibration)
        excavated = np.array(job.start, dtype=np.float64)
        by_period: list[PeriodAreas] = []
        checks: list[AdvanceFinding] = []
        grids: list[AdvanceGrid] = []
        pending: list[PeriodMdt] = []
        span = _PERIODS[1] / max(len(plan.periods), 1)
        access = prepared.access  # T51: la accesibilidad de las pistas de cada MDT (solo la trae «Calcular» o el recálculo con proyecto)
        filled = np.zeros(job.grid.shape, dtype=bool) if access is not None else None  # relleno y escombrera del avance y de los anteriores

        def process(item: PeriodMdt) -> Generator[Progress, None, None]:
            index = len(by_period)
            period = plan.periods[index]
            low = _PERIODS[0] + span * index
            assert item.mdt is not None and item.period == period.code
            target, temporary = paths(_SURFACE, period.code)
            kept.append(temporary)
            yield bar.at("advance_mdt", low + span * 0.4, f"Escribiendo el MDT del periodo «{period.shown}»…")
            writing = paced(_messages(write_surface_steps(Raster(job.grid, item.mdt, crs, vertical), target, temporary), f"Escribiendo el MDT del periodo «{period.shown}»…"), budget)
            digest = yield from _marks(writing, bar, "advance_mdt", low + span * 0.45)
            grids.append(AdvanceGrid(period.code, _SURFACE, temporary, digest))
            yield bar.at("advance_areas", low + span * 0.7, f"Áreas del periodo «{period.shown}»…")
            by_period.append(period_areas(job, calibration, weights, index, item))
            yield bar.at("advance_areas", low + span * 0.75, f"Áreas del periodo «{period.shown}»…")
            if calibration.window is not None:
                rows, cols = calibration.window
                excavated[rows, cols] = calibration.excavations[index]
            declared: list[np.ndarray] = [job.fill_input(fill.code).surface for fill in plan.fills if fill.period == period.code]
            if item.restoration is not None and calibration.window is not None:
                rows, cols = calibration.window
                layer = np.zeros(job.grid.shape, dtype=bool)
                layer[rows, cols] = item.restoration
                declared.append(layer)
            yield bar.at("advance_checks", low + span * 0.8, f"Comprobando el avance «{period.shown}»…")
            reach: PeriodAccess | None = None
            if access is not None:
                assert filled is not None
                for fill in plan.fills:  # el relleno o la escombrera de este avance se suma a los de los anteriores (RF-022-21)
                    if fill.period == period.code:
                        np.logical_or(filled, raised_cells(job.fill_input(fill.code).surface, job.start, min_thickness_m=job.min_thickness_m), out=filled)
                reach = access.of(period.code)
            work = check_steps(item.mdt, excavated, job.start, final, domain, declared, west_m=job.grid.west, north_m=job.grid.north, cell_m=job.grid.dx,
                               min_thickness_m=job.min_thickness_m, height_m=height, anchor_m=anchor, berm_m=berm, face_deg=face, tolerance_deg=job.face_tolerance_deg,
                               reachable=None if reach is None else reach.reachable, budget_s=budget)
            if reach is not None:
                assert filled is not None
                work = _checked(work, _curves(reach, filled, job.grid, plan.turn_radius_m, budget))
            found: Sequence[CheckFinding] = yield from _marks(paced(_messages(work, f"Comprobando el avance «{period.shown}»…"), budget), bar, "advance_checks", low + span * 0.9)
            checks.extend(advance_finding(entry, period, _front_of(calibration, entry.cell), face_tolerance_deg=job.face_tolerance_deg) for entry in found)

        yield bar.at("advance_compose", _PERIODS[0], "Componiendo el MDT de cada periodo…")
        composing = compose_steps(job, calibration, sink=pending.append, budget_s=budget)
        mdt: PlanMdt | None = None
        try:
            for progress in composing:
                while pending:
                    yield from process(pending.pop(0))
                if progress.result is None:
                    yield bar.at("advance_compose", _PERIODS[0] + span * (len(by_period) + 0.3), progress.message)
                else:
                    mdt = progress.result  # type: ignore[assignment]
        finally:
            composing.close()
        assert mdt is not None
        kept.extend(item.path for item in grids)
        areas = AdvanceAreas(plan.code, tuple(by_period), phase_fronts(plan))
        # 5 · los momentos: Σ avances contra la cubicación directa
        moments: AdvanceMoments = yield from _relay(
            moments_steps(job, figures, crs=crs, vertical=vertical, grid_paths=paths, tolerance_pct=prepared.stages_tolerance_pct, sources=dict(prepared.sources), budget_s=budget),
            bar, "advance_moments", _MOMENTS, "Comparando los avances con la cubicación directa…")
        stages = _stages_findings(moments, prepared.stages_tolerance_pct)
        findings = (*prepared.warnings, *unreachable, *calibration.findings, *(() if capacity is None else capacity.findings), *checks, *stages)
        outcome = AdvanceOutcome(plan.code, plan.effective_magnitude, calibration.dates, calibration.results, mdt.steps, (*figures.grids, *grids), findings)
        calculation = AdvanceCalculation(prepared, outcome, calibration, figures, capacity, tonnage, areas, mdt, moments, None, tuple(kept), folder, made)
        finished = True
        yield Progress("advance_done", _TOTAL, _TOTAL, "Avances calculados", result=calculation)
    finally:
        if not finished:
            for path in kept:
                _unlink(path)
            if made and folder is not None:
                shutil.rmtree(folder, ignore_errors=True)


def _stages_findings(moments: AdvanceMoments, tolerance_pct: float) -> tuple[AdvanceFinding, ...]:
    """El aviso ``res.advance_stages_diff`` del total y de cada fase cuya suma de los avances difiere de la directa más que la tolerancia (el desmonte o el terraplén, el que más)."""
    if moments.total is None:
        return ()
    found: list[AdvanceFinding] = []
    for item in (moments.total, *moments.phases):
        over = [entry for entry in (item.cut, item.fill) if entry.over and entry.diff_pct is not None]
        if not over:
            continue
        worst = max(over, key=lambda entry: abs(float(entry.diff_pct or 0.0)))
        shown = ALL_DOMAINS if item.phase == ALL_DOMAINS else (item.shown or item.phase)
        found.append(AdvanceFinding("res.advance_stages_diff", "", values={"phase": shown, "value": format_number(float(worst.diff_pct or 0.0), 2), "diff": format_number(worst.diff_m3, 2),
                                                                          "tolerance": format_number(tolerance_pct, 2)}))
    return tuple(found)
