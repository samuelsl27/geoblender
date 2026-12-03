# SPDX-License-Identifier: GPL-3.0-or-later
"""La calibración de la posición de un frente con el kernel de la 011 (spec 022, T14; HU-022-2; RF-022-12, 13; plan 022 §5.4 A9, P-7, P-8, P-9,
H-5, H-9; D-4, D-5, D-15; ADR-0034).

Por frente (los dominios de los frentes son disjuntos, P-9, así que se calibran uno a uno) y por periodo ``k`` se busca la posición ``d_k`` de su
cresta con ``V(d_k) = objetivo acumulado``. ``V`` es la **magnitud de D-4**: la suma de las toneladas de las unidades **útiles in situ** de la columna
(``Σ V·ρ``, con ``tonnage.tonnage``: **la misma función que la cubicación**) o, con la magnitud ``m3``, el desmonte en m³; de la excavación
**acumulada** ``mín(E[k−1], E_d)`` (``E_d`` es la de ``design.advance_surface`` con ``u = d − s``: la escalera rígida, T12) en las celdas del dominio del
frente **que cuentan para la producción** (D-15: una fase que no cuenta no entra en ``V``). El evaluador no tiene fórmula propia: es el **kernel de la 011**
(:class:`~reserves.kernel.Accumulators` y :func:`~reserves.kernel.band_step`) con los pesos celda-dominio **exactos** de ``reserves.polygons`` (la fracción de
cada celda dentro del dominio: los mismos de la cubicación, así que lo calibrado y lo cubicado no se desfasan), calculados **una vez**, sobre una
**rejilla ventana** (la caja del dominio más una celda, con la misma geometría de celda que la del proyecto) y por bandas; un ``Accumulators`` nuevo por
evaluación (el kernel suma cada fila una vez). **La calibración usa densidades y no K** (P-8): una unidad útil «suelta» se rechaza, y cambiar un K no mueve
ningún frente.

- :class:`KernelEvaluator` (``evaluate_steps(d) → V``, ``settle_steps(d)``): arma lo anterior a partir de un
  :class:`~reserves.plan_model.AdvanceJob` y un frente. Da el intervalo de búsqueda (:attr:`~KernelEvaluator.lower_m`, la posición en que la cresta entra
  en el dominio, ``V = 0``; :attr:`~KernelEvaluator.upper_m`, ``d_máx = s_máx + ⌈(z_ref − z_final_mín)/h⌉·a``: la escalera es escalonada y solo con el
  entero de bancos llega a la final en todo el dominio), la cota de referencia del frente (CALCULADA, P-6: el ancla por encima del máximo de la partida en el dominio, o la
  que fija el plan) y, tras asentar un periodo, su excavación acumulada (:attr:`~KernelEvaluator.excavation`) para el siguiente y para quien compone el MDT
  (T16). Rechaza antes de evaluar nada: sin columna en toneladas (``res.advance_column_missing``), una unidad útil suelta (``res.advance_loose_useful``), una útil sin
  densidad (``res.advance_density_missing``), un frente por azimut sin azimut (``res.advance_param_missing``) o por distancia sin un arranque en el dominio
  (``res.advance_start_missing``).
- :func:`solve_front_steps` (y :func:`solve_front`, de una vez): el resolutor, por pasos de ≤ 0,05 s y cancelables (cada banda del kernel es una unidad de trabajo),
  sobre **cualquier** evaluador con la interfaz de :class:`FrontEvaluator` (las pruebas del resolutor usan funciones conocidas). El último
  :class:`~core.project.model.Progress` lleva en ``result`` la :class:`FrontCalibration`: por periodo, la posición (m), lo alcanzado, el objetivo acumulado, el objetivo del
  periodo (la base de la tolerancia), si está fijado y las evaluaciones. El plan entero (varios frentes, la excavación combinada) es de :mod:`reserves.advance_fronts`.

**El resolutor.** Parte de ``V(d_máx)`` (lo alcanzable, una evaluación por frente: no cambia de un periodo a otro). Si el objetivo acumulado de algún periodo
supera lo alcanzable por más que la tolerancia de ese periodo, el frente **agota su dominio** (RF-022-13: ``res.advance_domain_exhausted`` con el frente, el
periodo, lo alcanzable, el objetivo y la causa; no se crea nada ni se reparte la diferencia en otro periodo o frente) y se rechaza **antes** de calibrar. Después, por
periodo, **regula falsi de Illinois** sobre el intervalo ``[d_{k−1}, d_máx]`` (``V`` es no decreciente y continua; el valor en ``d_{k−1}`` es lo alcanzado en el periodo anterior, sin
evaluarlo otra vez): se para cuando ``|V − objetivo acumulado| ≤ tolerancia % × objetivo del periodo`` (H-5: **no** del acumulado) o el intervalo es menor que
:data:`MIN_WIDTH_M` (10⁻⁶ m). Si el intervalo se agota sin llegar a la tolerancia hay un **salto** (``V`` crece más que la tolerancia en 10⁻⁶ m: ``res.advance_jump``
con el valor del salto y lo que queda del objetivo; con la escalera continua solo lo hace el umbral del espesor mínimo de la 011, que cuenta una celda con **todo**
su espesor, o un dominio que se acaba). La **bisección** es el respaldo: pasadas :data:`FALSI_LIMIT` evaluaciones del periodo (las 8 a 12 esperadas) se biseca, con
lo que el peor caso son ≈ 40 evaluaciones. Todo es determinista: orden de evaluación fijo, sin paralelismo y sin tiempos.

**T15 (frentes con reparto, modo por distancia y contorno fijado).** *Por distancia* (``mode = distance``): ``s`` es la distancia por el recinto (``design.advance_distance.geodesic``,
16 vecinos, P-5) desde las celdas de arranque que están en el dominio, calculada una vez (en pasos, :meth:`KernelEvaluator.prepare_steps`); lo que el camino no alcanza
(una parte del dominio sin conexión con el arranque) **no se excava nunca** y no entra en lo alcanzable (:attr:`~KernelEvaluator.unreachable_m2`); no hace falta azimut. *Un periodo
sin objetivo propio* (``period_target`` 0: el reparto del 0 %) no avanza: su posición y lo alcanzado son los del anterior, sin evaluar ni asentar. *Un avance fijado* (RF-022-14, D-9):
el evaluador lleva los contornos que la persona editó (``job.fixed`` del frente) y :meth:`KernelEvaluator.fixed_steps` mide ese periodo con ``u`` = la distancia con signo al contorno
(:mod:`reserves.advance_contour`) **más lo que la cara tarda en cortar el terreno** (``design.advance_surface.stair_daylight``, T58, H3-3: el borde de un área avanzada es donde empieza la
excavación, no la cresta de la escalera) y sin excavar fuera del área: ``E[k] = mín(E[k−1], E_contorno)`` en el dominio, lo alcanzado es su ``V`` (con su diferencia con el objetivo, que no se
corrige) y su posición, la de la cresta que da el borde más adelantado del área (la mayor coordenada del frente que alcanza el área dentro del dominio, más media celda y más ese avance de la
cresta). **Un contorno propuesto sin editar, vuelto a fijar, da el avance calibrado** a media celda de posición (el polígono es de celdas enteras). **Los avances posteriores se calibran contra el acumulado real**: la búsqueda parte de lo ya
excavado (``V`` no baja de lo fijado) y, si ya pasa del objetivo siguiente por más que la tolerancia, el frente **espera** (posición y alcanzado, los del fijado; sin error, sin
evaluar: el objetivo acumulado no cambia y lo ya excavado cuenta) hasta que un objetivo lo alcance. El fijado no se mueve: su excavación no depende de lo que se calibre después. Lo que
el contorno tiene fuera del dominio es el aviso ``res.advance_fixed_clipped`` (:attr:`FrontCalibration.findings`).

Las entradas del trabajo no se modifican; cerrar el generador a mitad no deja nada (el evaluador es de quien lo pasa). Python puro con numpy (nivel 9); de ``design`` solo
``advance_surface`` y ``advance_distance``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Generator, Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np

from ..core.params import ResolvedParam
from ..core.project.model import Progress
from ..design.advance_distance import geodesic_steps
from ..design.advance_surface import coordinate_azimuth, excavation, reference_level, stair, stair_daylight
from ..gis.grid import Grid
from .advance_calendar import FrontTarget, front_targets, schedule
from .advance_contour import FAR_M, Contour, contour_steps
from .kernel import Accumulators, BandValues, KernelResult, NegativeThickness, band_step
from .materials import Kind, Role, State, negative_thickness
from .messages import ResError
from .params import FrontParam, density_key, front_key, share_key
from .phases_rules import line_cells
from .plan_lacking import lacking_error, layer_label
from .plan_model import AdvanceFinding, AdvanceJob, AdvanceResult, Front, Plan
from .polygons import Polygon, Weights, domain_edges, weights
from .tonnage import ALL_DOMAINS, UnitVolume, tonnage
from .volumes import STEP_BUDGET_S, paced, step_budget

__all__ = [
    "FALSI_LIMIT",
    "MAX_EVALUATIONS",
    "MIN_WIDTH_M",
    "FixedOutcome",
    "FrontCalibration",
    "FrontEvaluator",
    "KernelEvaluator",
    "solve_front",
    "solve_front_steps",
]

MIN_WIDTH_M = 1e-6
"""El intervalo (m) por debajo del cual la búsqueda se da por agotada: un salto."""
FALSI_LIMIT = 12
"""Las evaluaciones de un periodo tras las cuales la regula falsi cede a la bisección (se esperan de 8 a 12 en total)."""
MAX_EVALUATIONS = 200
"""El tope de seguridad de evaluaciones de un periodo (un error del programa si se pasa: la bisección acaba en ≈ 40)."""
BAND_CELLS = 65_536
"""Las celdas de una banda del evaluador (≈ 15 ms de kernel con 8 unidades): una unidad de trabajo, para los pasos de 0,05 s."""
BAND_ROWS = 256
"""Las filas de una banda, como las de la cubicación, si la ventana es estrecha."""
_PHASE = "advance_calibrate"
_TOTAL = 12
_DOMAIN = "front"
"""El valor con que se unen las fases que cuentan de un frente en un solo dominio del kernel."""


class FrontEvaluator(Protocol):
    """Lo que el resolutor pide de un evaluador de un frente: la ``unit`` de ``V`` (``t`` o ``m³``), el intervalo de búsqueda (``lower_m``: donde ``V = 0`` si
    ``zero_at_lower``; ``upper_m``: donde la escalera ya llegó a la final en todo el dominio), ``evaluate_steps(d)`` (``V(d)`` con la excavación acumulada hasta el
    periodo anterior, por unidades de trabajo) y ``settle_steps(d)`` (da por hecho el periodo con la cresta en ``d``: la excavación acumulada pasa a ser la de ``d``).

    **Opcional** (T15; el resolutor lo pide por nombre, así que un evaluador sin avances fijados no lo tiene): ``fixed_periods`` (los códigos de los periodos que la persona fijó)
    y ``fixed_steps(period)`` (mide y asienta ese periodo con su contorno: da un :class:`FixedOutcome`)."""

    unit: str
    lower_m: float
    upper_m: float
    zero_at_lower: bool

    def evaluate_steps(self, position_m: float) -> Generator[None, None, float]: ...

    def settle_steps(self, position_m: float) -> Generator[None, None, None]: ...


@dataclass(frozen=True, slots=True)
class FixedOutcome:
    """Lo que da medir un periodo fijado (RF-022-14): su ``position_m`` (m; la mayor coordenada del frente que alcanza el área avanzada dentro del dominio, más media celda), lo
    alcanzado (``reached``, en la magnitud del plan) y lo que el contorno tiene fuera del dominio (``clipped_m2``, m²; 0 si nada) con su lugar (``clipped_place``, ``(x, y)`` absolutos)."""

    position_m: float
    reached: float
    clipped_m2: float = 0.0
    clipped_place: tuple[float, float] | None = None


@dataclass(frozen=True, slots=True)
class FrontCalibration:
    """La calibración de un frente: ``front`` (su código), el avance de cada periodo (``results``, en el orden del plan), lo alcanzable (``reachable``: ``V(d_máx)``, en la
    magnitud del plan), las evaluaciones del evaluador (``evaluations``, con la de lo alcanzable; la de cada periodo, en su :class:`~reserves.plan_model.AdvanceResult`) y los
    avisos (``findings``: ``res.advance_fixed_clipped`` de cada contorno fijado que se sale del dominio)."""

    front: str
    results: tuple[AdvanceResult, ...]
    reachable: float
    evaluations: int
    findings: tuple[AdvanceFinding, ...] = ()


# --- El evaluador del kernel ---------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class _Band:
    """Una banda de la ventana: sus filas (de la ventana), si tiene celdas que cuentan y sus pesos (``None`` sin ellas)."""

    rows: slice
    counted: bool
    weights: Weights | None


class KernelEvaluator:
    """``V(d)`` de un frente con el kernel de la 011 (ver el módulo): ``KernelEvaluator(job, front)``. :class:`ValueError` al crearlo, sin calcular nada, es un error del
    programa (un frente que no es del plan); los rechazos para el usuario son ``ResError``. Por distancia, crearlo mide la distancia por el recinto de una vez (≈ 0,7 s con
    400.000 celdas); :meth:`prepare` y :meth:`prepare_steps` la dan por pasos, cancelables."""

    def __init__(self, job: AdvanceJob, front: str) -> None:
        self._begin(job, front)
        for _ in self._build(job):
            pass

    @classmethod
    def prepare(cls, job: AdvanceJob, front: str) -> Generator[str, None, KernelEvaluator]:
        """Los pasos de preparar el evaluador (cada ``yield``, un mensaje; el valor de retorno, el evaluador): los mismos rechazos que al crearlo, **al llamar**, y la distancia por
        el recinto (frente por distancia) por pasos. Cerrar el generador a mitad no deja nada."""
        self = cls.__new__(cls)
        self._begin(job, front)
        return self._prepared(job)

    @classmethod
    def prepare_steps(cls, job: AdvanceJob, front: str, *, budget_s: float = STEP_BUDGET_S) -> Iterator[Progress]:
        """:meth:`prepare` en pasos de ``budget_s`` como mucho (:class:`~core.project.model.Progress`): el último lleva el evaluador en ``result``."""
        budget = step_budget(budget_s)
        return _progress(cls.prepare(job, front), budget, "Frente preparado")

    def _prepared(self, job: AdvanceJob) -> Generator[str, None, KernelEvaluator]:
        yield from self._build(job)
        return self

    def _begin(self, job: AdvanceJob, front: str) -> None:
        """Lo que se rechaza antes de calcular nada y los datos del frente (sin ventana ni pesos)."""
        if not isinstance(job, AdvanceJob):
            raise TypeError(f"se evalúa un AdvanceJob, no {job!r}")
        plan = job.plan
        try:
            spec = plan.front(front)
        except KeyError:
            raise ValueError(f"el plan «{plan.code}» no tiene el frente «{front}»") from None
        if spec.mode != "distance" and spec.azimuth_deg is None:
            key = front_key(plan.code, spec.code, FrontParam.AZIMUTH)
            raise lacking_error(plan, (key,))
        self.plan: Plan = plan
        self.front: str = spec.code
        self.magnitude: str = plan.effective_magnitude
        self.unit: str = "t" if self.magnitude == "t" else "m³"
        self.evaluations = 0
        self._job = job
        self._spec = spec
        self._fixed = {item.period: item for item in job.fixed if item.front == spec.code}
        self.fixed_periods: frozenset[str] = frozenset(self._fixed)
        """Los códigos de los periodos que la persona fijó a mano para este frente (RF-022-14)."""
        if self.magnitude == "t":
            self._check_tonnes(job)

    # --- La preparación ---

    def _check_tonnes(self, job: AdvanceJob) -> None:
        """Rechaza lo que impide pesar la magnitud en toneladas: sin columna, una útil suelta (P-8) o una útil sin densidad (RF-022-13)."""
        plan, column = job.plan, job.column
        if column is None:
            raise ResError("res.advance_column_missing", obj=f"Plan de avances «{plan.shown}»", field="column", value="t", plan=plan.shown)
        column.validate()
        for unit in column.units:
            elements = [(None, unit.shown, unit.role)] if unit.kind is not Kind.COMPOUND else [
                (item.code, f"{unit.shown} ▸ {item.name.strip() or item.code}", item.role) for item in unit.components]
            for code, shown, role in elements:
                if role is not Role.USEFUL:
                    continue
                if unit.state is State.LOOSE:
                    raise ResError("res.advance_loose_useful", obj=f"Unidad «{unit.shown}»", field="state", value=unit.shown)
                raw = job.params.get(density_key(unit.code, code))
                if (raw.value if isinstance(raw, ResolvedParam) else raw) is None:
                    raise ResError("res.advance_density_missing", obj=f"Unidad «{shown}»", field=density_key(unit.code, code), value=shown)

    def _build(self, job: AdvanceJob) -> Generator[str, None, None]:
        """La ventana, los pesos, la coordenada del frente y los límites de la búsqueda (una vez; por distancia, con los pasos de la distancia por el recinto)."""
        spec = self._spec
        grid = job.grid
        phases = [job.phase(name) for name in spec.domain]
        every = [part for phase in phases for part in phase.polygons]
        counting = [part for phase in phases if phase.counts for part in phase.polygons]
        self._phase_polygons: tuple[Polygon, ...] = tuple(every)
        self._empty = True
        self.lower_m, self.upper_m, self.zero_at_lower, self.z_ref_m = 0.0, 0.0, True, spec.z_ref_m
        self._window: tuple[slice, slice] | None = None
        self._unreach: np.ndarray | None = None
        self._unreachable_m2 = 0.0
        window = _window(grid, every)
        if window is None or not counting:
            return
        r0, r1, c0, c1 = window
        sub = Grid(grid.west + c0 * grid.dx, grid.north - r0 * grid.dy, grid.dx, grid.dy, c1 - c0, r1 - r0)
        self._grid = sub
        self._window = (slice(r0, r1), slice(c0, c1))
        shown = f"Preparando el frente «{spec.shown}»…"
        counting_edges = _edges(counting, sub)
        counted = yield from _inside_steps(counting_edges, sub, shown)
        domain = counted if len(counting) == len(every) else (yield from _inside_steps(_edges(every, sub), sub, shown))
        fronts = job.front_input(spec.code)
        rows, cols = self._window
        self._start = np.ascontiguousarray(job.start[rows, cols])
        self._final = np.ascontiguousarray(fronts.final[rows, cols])
        yield shown
        if spec.mode == "distance":
            found = yield from self._distance(sub, domain, fronts.start_xy)
            reach = np.isfinite(found)
            self._unreach = ~reach
            self._unreachable_m2 = float((domain & self._unreach).sum()) * sub.dx * sub.dy
            self._s = np.where(reach, found, _FAR_S_M)
        else:
            xx, yy = grid.centers(rows=rows)
            self._s = coordinate_azimuth(xx[:, cols], yy[:, cols], fronts.start_xy, float(spec.azimuth_deg or 0.0))
            reach = np.ones(sub.shape, dtype=bool)
        yield shown
        profile = fronts.profile
        self._profile = profile
        self._tan = math.tan(math.radians(profile.face_deg))
        valid_domain = domain & np.isfinite(self._start)
        valid = counted & np.isfinite(self._start) & np.isfinite(self._final) & reach
        if not valid.any() or not valid_domain.any():
            self._window = None
            return
        self._valid = valid
        ground_max = float(self._start[valid_domain].max())
        z_ref = spec.z_ref_m if spec.z_ref_m is not None else reference_level(profile.anchor_m, profile.height_m, ground_max)
        self.z_ref_m = float(z_ref)
        self.zero_at_lower = self.z_ref_m >= ground_max
        self.lower_m = float(self._s[valid].min())
        benches = max(0, math.ceil((self.z_ref_m - float(self._final[valid].min())) / profile.height_m))
        self.upper_m = float(self._s[valid].max()) + benches * profile.run_m
        self._empty = False
        self._domain = domain
        self._domain.flags.writeable = False
        self._previous = self._start.copy()
        per_band = max(1, min(BAND_ROWS, BAND_CELLS // sub.ncols))
        bands = []
        for first in range(0, sub.nrows, per_band):
            band = slice(first, min(first + per_band, sub.nrows))
            found = weights([counting_edges[0].edges], None, sub, band)
            bands.append(_Band(band, bool(np.any(found.domain == 0)), found))
            yield shown
        self._bands = tuple(bands)
        column = job.column
        self._column = column if self.magnitude == "t" else None
        self._units = 0 if column is None or self.magnitude != "t" else len(column.units)
        self._bases: list[np.ndarray | None] = []
        self._thicknesses: list[np.ndarray | None] = []
        if self._column is not None:
            for unit in self._column.units:
                self._bases.append(None if unit.base is None else np.ascontiguousarray(_layer(job.bases, unit.code, "base", rows, cols)))
                self._thicknesses.append(None if unit.thickness is None else np.ascontiguousarray(_layer(job.thicknesses, unit.code, "espesor", rows, cols)))
                yield shown

    # --- Lo que se ve ---

    def _need(self) -> tuple[slice, slice]:
        if self._window is None:
            raise ValueError("el dominio del frente no tiene celdas con dato que cuenten")
        return self._window

    @property
    def window(self) -> tuple[slice, slice]:
        """Las filas y las columnas de la rejilla del trabajo que cubre la ventana (la caja del dominio más una celda). ``ValueError`` si el frente no tiene nada que calibrar."""
        return self._need()

    @property
    def grid(self) -> Grid:
        """La rejilla de la ventana (la misma celda que la del proyecto)."""
        self._need()
        return self._grid

    @property
    def domain(self) -> np.ndarray:
        """Las celdas de la ventana que tocan las fases del dominio (cuenten o no), de solo lectura."""
        self._need()
        return self._domain

    @property
    def excavation(self) -> np.ndarray:
        """La excavación acumulada del frente en la ventana (de solo lectura): la partida donde no hay dominio y, en él, la de la última posición asentada
        (``mín(E[k−1], E_d)``); la de partida si aún no se asentó ninguna."""
        self._need()
        view = self._previous.view()
        view.flags.writeable = False
        return view

    @property
    def empty(self) -> bool:
        """Si el frente no tiene nada que calibrar (sin celdas con dato que cuenten en su dominio): no tiene ventana ni excavación."""
        return self._window is None

    @property
    def coordinate(self) -> np.ndarray:
        """La coordenada del frente ``s`` en la ventana (m; de solo lectura): por azimut, la proyección sobre él; por distancia, la distancia por el recinto, ``NaN`` en lo que el camino
        no alcanza (fuera del dominio o sin conexión con el arranque)."""
        self._need()
        found = self._s.copy() if self._unreach is None else np.where(self._unreach, np.nan, self._s)
        found.flags.writeable = False
        return found

    @property
    def unreachable_m2(self) -> float:
        """El área (m²) del dominio a la que el camino desde el arranque no llega (por distancia; 0 por azimut): no se excava nunca y no entra en lo alcanzable."""
        return self._unreachable_m2

    # --- La distancia por el recinto ---

    def _distance(self, sub: Grid, domain: np.ndarray, start_xy: np.ndarray) -> Generator[str, None, np.ndarray]:
        """``s`` por el recinto en la ventana (``NaN`` donde no llega): desde las celdas de arranque que están en el dominio, ``geodesic_steps`` con 16 vecinos."""
        spec = self._spec
        if abs(sub.dx - sub.dy) > 1e-9 * max(sub.dx, sub.dy):
            raise ValueError(f"la distancia por el recinto pide celdas cuadradas, no de {sub.dx} × {sub.dy} m")
        cells = _start_cells(start_xy, sub)
        if cells.shape[0]:
            cells = cells[domain[cells[:, 0], cells[:, 1]]]
        if cells.shape[0] == 0:
            key = front_key(self.plan.code, spec.code, FrontParam.START)
            raise ResError("res.advance_start_missing", obj=f"Frente «{spec.shown}»", field=key, value=layer_label(str(spec.start)) if spec.start else "—", front=spec.shown)
        found: np.ndarray | None = None
        steps = geodesic_steps(domain, cells, sub.dx)
        with closing(steps):
            for progress in steps:
                if isinstance(progress.result, np.ndarray):
                    found = progress.result
                else:
                    yield f"Midiendo la distancia por el recinto del frente «{spec.shown}»…"
        if found is None:  # inalcanzable: el último paso lleva el resultado
            raise RuntimeError("la distancia por el recinto no dio resultado")
        return found

    # --- Las unidades de trabajo ---

    def _excavate(self, rows: slice, u: np.ndarray) -> np.ndarray:
        """La excavación ``E`` en las filas ``rows`` de la ventana con la escalera medida a la distancia ``u`` (m) de la cresta (``advance_surface``); lo que el camino no alcanza,
        la partida."""
        profile = self._profile
        tread = stair(u, profile.height_m, self._tan, profile.berm_m, profile.anchor_m, self.z_ref_m)
        found = excavation(self._start[rows], self._final[rows], tread)
        if self._unreach is not None:
            found = np.where(self._unreach[rows], self._start[rows], found)
        return found

    def _tread(self, rows: slice, position_m: float) -> np.ndarray:
        """``E_d`` en las filas ``rows`` de la ventana (la escalera con la cresta en ``position_m`` y la excavación de ``advance_surface``)."""
        return self._excavate(rows, position_m - self._s[rows])

    def evaluate_steps(self, position_m: float) -> Generator[None, None, float]:
        """``V(position_m)``: el kernel sobre la excavación acumulada ``mín(E[k−1], E_d)``, una banda por unidad de trabajo (``yield``). Una evaluación nueva, un
        ``Accumulators`` nuevo."""
        position = _finite(position_m, "la posición del frente")
        self.evaluations += 1
        if self._empty or self._window is None:
            yield
            return 0.0
        accumulators = Accumulators(self._grid, domains=1, min_thickness_m=self._job.min_thickness_m, units=self._units, presence_m=self._job.presence_m)
        for band in self._bands:
            rows = band.rows
            start = self._start[rows]
            final = np.minimum(self._previous[rows], self._tread(rows, position)) if band.counted else start
            values = BandValues(rows.start, start, final, bases=tuple(None if item is None else item[rows] for item in self._bases),
                                thicknesses=tuple(None if item is None else item[rows] for item in self._thicknesses))
            try:
                band_step(accumulators, values, band.weights)
            except NegativeThickness as error:
                assert self._column is not None
                raise negative_thickness(self._column.units[error.unit], error.value) from None
            yield
        return self._figure(accumulators.result())

    def measure_steps(self, surface: np.ndarray) -> Generator[None, None, float]:
        """``V`` de la excavación ``surface`` (m, de la forma de la ventana; en las celdas del dominio, la que se mide; fuera, no cuenta): el mismo kernel que :meth:`evaluate_steps`, una banda
        por unidad de trabajo, **sin contar como evaluación** ni asentar nada (spec 032, T31: lo alcanzado con las rampas por guía de un avance, que se insertan tras calibrar)."""
        if self._empty or self._window is None:
            yield
            return 0.0
        found = np.asarray(surface, dtype=np.float64)
        if found.shape != self._start.shape:
            raise ValueError(f"la excavación que se mide es de la forma de la ventana {self._start.shape}, no {found.shape}")
        accumulators = Accumulators(self._grid, domains=1, min_thickness_m=self._job.min_thickness_m, units=self._units, presence_m=self._job.presence_m)
        for band in self._bands:
            rows = band.rows
            start = self._start[rows]
            final = np.where(self._domain[rows], found[rows], start) if band.counted else start
            values = BandValues(rows.start, start, final, bases=tuple(None if item is None else item[rows] for item in self._bases),
                                thicknesses=tuple(None if item is None else item[rows] for item in self._thicknesses))
            try:
                band_step(accumulators, values, band.weights)
            except NegativeThickness as error:
                assert self._column is not None
                raise negative_thickness(self._column.units[error.unit], error.value) from None
            yield
        return self._figure(accumulators.result())

    def _figure(self, result: KernelResult) -> float:
        """``V``: el desmonte del dominio (m³) o las toneladas de las unidades útiles in situ (``tonnage.tonnage``: la de la cubicación)."""
        if self._column is None:
            return float(result.cut_m3[1])
        assert result.unit_volume_m3 is not None
        volumes = [UnitVolume(ALL_DOMAINS, None, unit.code, float(result.unit_volume_m3[1, number])) for number, unit in enumerate(self._column.units)]
        total = tonnage(volumes, self._column, self._job.params).total.useful_t
        if total is None:  # inalcanzable: lo comprobó _check_tonnes
            raise ValueError("las toneladas útiles del frente no se pueden calcular")
        return float(total)

    def settle_steps(self, position_m: float) -> Generator[None, None, None]:
        """Da por hecho el periodo con la cresta en ``position_m``: la excavación acumulada pasa a ser ``mín(E[k−1], E_d)`` en el dominio (fuera, la partida). Se
        rehace entera en una copia y solo se cambia al terminar (cerrar a mitad no deja nada)."""
        position = _finite(position_m, "la posición del frente")
        if self._empty or self._window is None:
            yield
            return
        found = self._previous.copy()
        for band in self._bands:
            rows = band.rows
            found[rows] = np.where(self._domain[rows], np.minimum(self._previous[rows], self._tread(rows, position)), self._start[rows])
            yield
        self._previous = found

    def fixed_steps(self, period: str) -> Generator[None, None, FixedOutcome]:
        """Mide **y asienta** el periodo ``period`` fijado a mano (RF-022-14; ver el módulo): el contorno del área avanzada, ``u`` su distancia con signo, la excavación
        ``mín(E[k−1], E_contorno)`` en el dominio (fuera, la partida) y su ``V``: da la :class:`FixedOutcome` (con lo que el contorno tiene fuera del dominio). Una evaluación. Se rehace
        entera en una copia y solo se cambia al terminar (cerrar a mitad no deja nada). :class:`ValueError` si el periodo no está fijado."""
        try:
            item = self._fixed[period]
        except KeyError:
            raise ValueError(f"el avance «{self.front}/{period}» no está fijado") from None
        if self._empty or self._window is None:
            yield
            return FixedOutcome(self.lower_m, 0.0)
        job = self._job
        steps = contour_steps(item.polygons, job.grid, self._window, self._phase_polygons, ground=job.start, final=job.front_input(self.front).final,
                              min_thickness_m=job.min_thickness_m)
        try:
            while True:
                next(steps)
                yield
        except StopIteration as stop:
            contour: Contour = stop.value
        self.evaluations += 1
        reach = self._reach(contour)
        accumulators = Accumulators(self._grid, domains=1, min_thickness_m=self._job.min_thickness_m, units=self._units, presence_m=self._job.presence_m)
        found = self._previous.copy()
        for band in self._bands:
            rows = band.rows
            start = self._start[rows]
            combined = np.minimum(self._previous[rows], self._excavate(rows, reach[rows]))
            values = BandValues(rows.start, start, combined if band.counted else start,
                                bases=tuple(None if base is None else base[rows] for base in self._bases),
                                thicknesses=tuple(None if thickness is None else thickness[rows] for thickness in self._thicknesses))
            try:
                band_step(accumulators, values, band.weights)
            except NegativeThickness as error:
                assert self._column is not None
                raise negative_thickness(self._column.units[error.unit], error.value) from None
            found[rows] = np.where(self._domain[rows], combined, start)
            yield
        reached = self._figure(accumulators.result())
        cells = contour.inside & self._valid
        position = self.lower_m
        if cells.any():  # la cresta que da el borde más adelantado del área: el borde (a media celda del último centro de dentro) más lo que la cara tarda en cortar el terreno
            front = np.where(cells, self._s, -np.inf)
            row, col = np.unravel_index(int(np.argmax(front)), front.shape)
            position = float(front[row, col]) + 0.5 * self._grid.dx + float(self._daylight(contour)[row, col])
        self._previous = found
        return FixedOutcome(position, reached, contour.clipped_m2, contour.clipped_place)

    def _daylight(self, contour: Contour) -> np.ndarray:
        """Lo que la cresta de la escalera queda **por delante del borde** del área en cada celda de la ventana (m; T58): la cara baja desde la cota de referencia y corta el terreno a ``stair_daylight`` por
        detrás de la cresta, así que el borde de un área avanzada (la línea donde empieza la excavación) no es la cresta. Se mide con la cota de la partida donde acaba el área (``contour.edge_ground``,
        menos el espesor mínimo: la excavación cuenta desde ahí). Es 0 donde no hay borde (el área ocupa toda la rejilla)."""
        profile = self._profile
        ground = contour.edge_ground
        if ground is None:  # inalcanzable: el evaluador siempre pide la partida
            raise RuntimeError("el contorno no trae la cota del borde")
        found = stair_daylight(ground - self._job.min_thickness_m, profile.height_m, self._tan, profile.berm_m, self.z_ref_m)
        return np.where(np.isfinite(found), found, 0.0)

    def _reach(self, contour: Contour) -> np.ndarray:
        """La distancia ``u`` a la cresta de la escalera de cada celda de la ventana para medir un avance fijado (T58): dentro del área, su distancia con signo al borde más lo que la cresta queda por delante
        de él (:meth:`_daylight`); fuera, ``−FAR_M`` (no se excava: el polígono es el área avanzada)."""
        return np.where(contour.inside, contour.u + self._daylight(contour), -FAR_M)


_FAR_S_M = 1.0e7
"""La coordenada (m) que se da a lo que el camino por el recinto no alcanza: tan por delante que la escalera no llega y no se excava (``u`` ≈ −10⁷ m)."""


def _start_cells(points: np.ndarray, grid: Grid) -> np.ndarray:
    """Las celdas de arranque ``(fila, columna)`` (``int64``, ``(n, 2)``) de un punto o una línea (``points``, absolutos, ``(k, 2)``) en ``grid``: de una línea, las que pisa con
    longitud (``phases_rules.line_cells``); de un punto o de una línea sin longitud, la celda de cada vértice. Las que caen fuera de ``grid`` no se dan."""
    if points.shape[0] > 1:
        rows, cols = line_cells(points, grid)
        if rows.size:
            return np.stack([rows, cols], axis=1).astype(np.int64)
    col = np.floor((points[:, 0] - grid.west) / grid.dx).astype(np.int64)
    row = np.floor((grid.north - points[:, 1]) / grid.dy).astype(np.int64)
    keep = (row >= 0) & (row < grid.nrows) & (col >= 0) & (col < grid.ncols)
    return np.stack([row[keep], col[keep]], axis=1)


def _finite(value: float, what: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{what} es un número finito, no {value!r}")
    return number


def _window(grid: Grid, polygons: Sequence[Polygon]) -> tuple[int, int, int, int] | None:
    """Las filas y las columnas (``r0, r1, c0, c1``) de la caja de los ``polygons`` más una celda, dentro de la rejilla; ``None`` si no toca ninguna."""
    points = np.concatenate([ring for part in polygons for ring in part.rings])
    c0 = math.floor((float(points[:, 0].min()) - grid.west) / grid.dx) - 1
    c1 = math.floor((float(points[:, 0].max()) - grid.west) / grid.dx) + 2
    r0 = math.floor((grid.north - float(points[:, 1].max())) / grid.dy) - 1
    r1 = math.floor((grid.north - float(points[:, 1].min())) / grid.dy) + 2
    c0, c1, r0, r1 = max(c0, 0), min(c1, grid.ncols), max(r0, 0), min(r1, grid.nrows)
    if c1 <= c0 or r1 <= r0:
        return None
    return r0, r1, c0, c1


def _edges(parts: Sequence[Polygon], grid: Grid) -> tuple:
    """Las aristas de los ``parts`` unidos en **un** dominio (relativas a la esquina suroeste de ``grid``: ``reserves.polygons.domain_edges``)."""
    return domain_edges([Polygon(part.fid, _DOMAIN, part.rings) for part in parts], grid)


def _inside_steps(edges: tuple, grid: Grid, message: str) -> Generator[str, None, np.ndarray]:
    """Las celdas de ``grid`` que tocan el dominio de ``edges`` (peso > 0), como una máscara, **por bandas** (una unidad de trabajo por banda, ``message``): con la rejilla entera en una
    sola llamada, la preparación de un frente pasaba de 0,2 s con varios millones de celdas (RNF-022-05). Bit a bit lo mismo que de una vez (``reserves.polygons.weights`` por bandas)."""
    mask = np.zeros(grid.shape, dtype=bool)
    per_band = max(1, min(BAND_ROWS, BAND_CELLS // grid.ncols))
    for first in range(0, grid.nrows, per_band):
        found = weights([edges[0].edges], None, grid, slice(first, min(first + per_band, grid.nrows)))
        chosen = (found.domain == 0) & (found.weight > 0.0)
        mask[found.rows[chosen], found.cols[chosen]] = True
        yield message
    return mask


def _layer(layers: object, code: str, what: str, rows: slice, cols: slice) -> np.ndarray:
    """La rejilla de ``what`` (base o espesor) de la unidad ``code`` en la ventana; ``ValueError`` si el trabajo no la trae (la preparación la pide siempre)."""
    try:
        return layers[code][rows, cols]  # type: ignore[index]
    except KeyError:
        raise ValueError(f"el trabajo no trae la rejilla de {what} de la unidad «{code}»") from None


# --- El resolutor --------------------------------------------------------------------------------------------------------------------


def solve_front_steps(plan: Plan, front: str, targets: Sequence[FrontTarget], evaluator: FrontEvaluator, *, budget_s: float = STEP_BUDGET_S,
                      falsi_limit: int = FALSI_LIMIT, after_period: Callable[[str], None] | None = None) -> Iterator[Progress]:
    """Los pasos de la calibración del frente ``front`` de ``plan`` (su código) con ``evaluator``, de ``budget_s`` como mucho: ``targets`` son los de
    :func:`~reserves.advance_calendar.front_targets` de ese frente, uno por periodo del plan y en su orden. El último :class:`~core.project.model.Progress` lleva la
    :class:`FrontCalibration` en ``result``.

    Al llamar, sin evaluar nada: :class:`ValueError` si los objetivos no son los del frente y los periodos del plan o alguno es negativo, el presupuesto o el
    límite de la regula falsi no valen. Al avanzar, los rechazos para el usuario: ``res.advance_domain_exhausted`` y ``res.advance_jump`` (RF-022-13), antes de crear
    nada (los periodos fijados y los de objetivo 0 no cuentan para ellos). Un periodo con ``period_target`` 0 (reparto del 0 %) no avanza; uno fijado (``evaluator.fixed_periods``) se
    mide con su contorno y los posteriores se calibran contra lo ya excavado (ver el módulo). ``after_period(código)`` se llama al acabar cada periodo, también los que no avanzan
    (quien compone la excavación guarda ahí la del evaluador). Cerrar el generador a mitad no deja nada."""
    try:
        spec = plan.front(front)
    except KeyError:
        raise ValueError(f"el plan «{plan.code}» no tiene el frente «{front}»") from None
    chosen = tuple(targets)
    if not all(isinstance(item, FrontTarget) and item.front == front for item in chosen):
        raise ValueError(f"los objetivos no son todos del frente «{front}»")
    if [item.period for item in chosen] != [period.code for period in plan.periods]:
        raise ValueError("los objetivos no son los de los periodos del plan, en su orden")
    if any(not item.period_target >= 0.0 for item in chosen):
        raise ValueError("el objetivo de un periodo del frente es ≥ 0 (0: el reparto del 0 %)")
    if isinstance(falsi_limit, bool) or not isinstance(falsi_limit, int) or falsi_limit < 0:
        raise ValueError(f"el límite de la regula falsi es un entero ≥ 0, no {falsi_limit!r}")
    budget = step_budget(budget_s)
    return _progress(_work(plan, spec.code, spec.shown, chosen, evaluator, falsi_limit, after_period), budget, "Frente calibrado")


def solve_front(job: AdvanceJob, front: str, targets: Sequence[FrontTarget] | None = None) -> FrontCalibration:
    """:func:`solve_front_steps` de una vez con un :class:`KernelEvaluator` de ``job``: la :class:`FrontCalibration`. Sin ``targets``, los del calendario del plan
    (un periodo «el resto» los necesita aparte: ``ValueError``). Mismos rechazos."""
    plan = job.plan
    if targets is None:
        targets = tuple(item for item in front_targets(plan, schedule(plan)) if item.front == front)
    evaluator = KernelEvaluator(job, front)
    last: Progress | None = None
    for last in solve_front_steps(plan, front, targets, evaluator):
        pass
    if last is None or not isinstance(last.result, FrontCalibration):  # inalcanzable: el último paso lo lleva
        raise RuntimeError("la calibración no dio resultado")
    return last.result


def _progress(work: Generator[str, None, Any], budget_s: float, finished: str) -> Iterator[Progress]:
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


def _evaluate(evaluator: FrontEvaluator, position_m: float, message: str) -> Generator[str, None, float]:
    """``evaluator.evaluate_steps`` con el mensaje de cada unidad."""
    steps = evaluator.evaluate_steps(position_m)
    try:
        while True:
            next(steps)
            yield message
    except StopIteration as stop:
        return float(stop.value)


def _settle(evaluator: FrontEvaluator, position_m: float, message: str) -> Generator[str, None, None]:
    steps = evaluator.settle_steps(position_m)
    try:
        while True:
            next(steps)
            yield message
    except StopIteration:
        return


def _fixed(evaluator: FrontEvaluator, period: str, message: str) -> Generator[str, None, FixedOutcome]:
    """``evaluator.fixed_steps`` (el periodo fijado: mide y asienta) con el mensaje de cada unidad."""
    steps = evaluator.fixed_steps(period)  # type: ignore[attr-defined]
    try:
        while True:
            next(steps)
            yield message
    except StopIteration as stop:
        return stop.value  # type: ignore[no-any-return]


def _work(plan: Plan, code: str, shown: str, targets: tuple[FrontTarget, ...], evaluator: FrontEvaluator, falsi_limit: int,
          after_period: Callable[[str], None] | None) -> Generator[str, None, FrontCalibration]:
    """La calibración del frente, unidad a unidad (RF-022-12, 13, 14)."""
    names = {period.code: period.shown for period in plan.periods}
    unit = evaluator.unit
    fraction = plan.effective_tolerance_pct / 100.0
    fixed = frozenset(getattr(evaluator, "fixed_periods", ()))
    if not targets:
        return FrontCalibration(code, (), 0.0, 0)
    reachable = yield from _evaluate(evaluator, evaluator.upper_m, f"Midiendo lo que alcanza el frente «{shown}»…")
    evaluations = 1
    for item in targets:
        if item.period in fixed or item.period_target <= 0.0:  # el fijado se mide y el de 0 % no avanza: ninguno busca nada
            continue
        if item.cumulative > reachable + fraction * item.period_target:
            raise ResError("res.advance_domain_exhausted", obj=f"Frente «{shown}»", field=share_key(plan.code, code, item.period), value=item.cumulative,
                           front=shown, period=names[item.period], reachable=reachable, unit=unit)
    lower, value_lower = evaluator.lower_m, (0.0 if evaluator.zero_at_lower else None)
    last_position, reached_before, floor_is_fixed = evaluator.lower_m, 0.0, False
    results: list[AdvanceResult] = []
    findings: list[AdvanceFinding] = []
    for item in targets:
        if item.period in fixed:
            message = f"Midiendo el avance fijado del frente «{shown}» en el periodo «{names[item.period]}»…"
            outcome = yield from _fixed(evaluator, item.period, message)
            evaluations += 1
            results.append(AdvanceResult(code, item.period, outcome.position_m, outcome.reached, item.cumulative, item.period_target, True, 1))
            if outcome.clipped_m2 > 0.0:
                findings.append(AdvanceFinding("res.advance_fixed_clipped", item.period, code, outcome.clipped_place, area_m2=outcome.clipped_m2,
                                               values={"advance": f"{shown} · {names[item.period]}", "value": outcome.clipped_m2}))
            last_position, reached_before, floor_is_fixed = outcome.position_m, outcome.reached, True
            lower, value_lower = evaluator.lower_m, (outcome.reached if evaluator.zero_at_lower else None)
        elif item.period_target <= 0.0:  # el reparto del 0 %: el frente no avanza en este periodo
            results.append(AdvanceResult(code, item.period, last_position, reached_before, item.cumulative, 0.0, False, 0))
        else:
            message = f"Calibrando el frente «{shown}» en el periodo «{names[item.period]}»…"
            if value_lower is None:
                value_lower = yield from _evaluate(evaluator, lower, message)
                evaluations += 1
            tolerance = fraction * item.period_target
            if floor_is_fixed and value_lower > item.cumulative + tolerance:  # lo fijado ya pasa de este objetivo: el frente espera (D-9)
                results.append(AdvanceResult(code, item.period, last_position, reached_before, item.cumulative, item.period_target, False, 0))
            else:
                def jump_error(jump: float, diff: float, item: FrontTarget = item) -> ResError:
                    return ResError("res.advance_jump", obj=f"Frente «{shown}»", field=share_key(plan.code, code, item.period), value=jump, front=shown,
                                    period=names[item.period], diff=diff, unit=unit)

                position, reached, used = yield from _solve(evaluator, lower, value_lower, evaluator.upper_m, reachable, item.cumulative, tolerance, falsi_limit,
                                                            message, jump_error)
                evaluations += used
                results.append(AdvanceResult(code, item.period, position, reached, item.cumulative, item.period_target, False, used))
                yield from _settle(evaluator, position, message)
                lower, value_lower = position, reached
                last_position, reached_before, floor_is_fixed = position, reached, False
        if after_period is not None:
            after_period(item.period)
    return FrontCalibration(code, tuple(results), reachable, evaluations, tuple(findings))


def _solve(evaluator: FrontEvaluator, lower: float, value_lower: float, upper: float, value_upper: float, target: float, tolerance: float, falsi_limit: int,
           message: str, jump_error: Callable[[float, float], ResError]) -> Generator[str, None, tuple[float, float, int]]:
    """La posición de ``V = target`` en ``[lower, upper]`` (con ``V(lower)`` y ``V(upper)`` ya conocidos) dentro de ``tolerance``: regula falsi de Illinois y, pasadas
    ``falsi_limit`` evaluaciones, bisección. Devuelve ``(posición, V, evaluaciones)``; el intervalo agotado es ``jump_error(salto, diferencia)``."""
    if abs(value_lower - target) <= tolerance:
        return lower, value_lower, 0
    if value_lower > target:  # el periodo anterior ya pasó del objetivo por más que la tolerancia: no hay a dónde ir
        raise jump_error(value_lower - target, value_lower - target)
    if abs(value_upper - target) <= tolerance:
        return upper, value_upper, 0
    a, b, va, vb = lower, upper, value_lower, value_upper
    fa, fb = va - target, vb - target
    side = 0
    used = 0
    while True:
        if b - a < MIN_WIDTH_M:
            raise jump_error(vb - va, min(abs(va - target), abs(vb - target)))
        if used >= MAX_EVALUATIONS:  # inalcanzable: la bisección acaba mucho antes
            raise RuntimeError("la calibración no converge")
        c = 0.5 * (a + b) if used >= falsi_limit else (a * fb - b * fa) / (fb - fa)
        if not a < c < b:
            c = 0.5 * (a + b)
        vc = yield from _evaluate(evaluator, c, message)
        used += 1
        fc = vc - target
        if abs(fc) <= tolerance:
            return c, vc, used
        if fc < 0.0:
            a, va, fa = c, vc, fc
            if side == -1:
                fb *= 0.5
            side = -1
        else:
            b, vb, fb = c, vc, fc
            if side == 1:
                fa *= 0.5
            side = 1
