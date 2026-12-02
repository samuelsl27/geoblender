# SPDX-License-Identifier: GPL-3.0-or-later
"""El estado de los destinos al final de cada periodo, a petición (``des.dump_stage``; spec 031, T23; HU-031-3; RF-031-17, 18 y 24; RF-022-15; RF-015-29; plan 031 §5.2.3, §5.3.1, §5.3.2 y §5.4 A13;
ADR-0035; HT-3).

Con el balance de tierras (``res.balance``), el volumen acumulado de cada destino al final de un periodo es la suma de lo que se le colocó hasta él. **Esta operación da su superficie**: la del cierre a
un volumen (A4, :func:`design.dump_surface.close_to_volume_steps`) **sobre el apoyo del destino** —sobre el terreno o la superficie de la cadena en una escombrera exterior; en un relleno de hueco, sobre el
hueco **de ese periodo**, sin rellenar donde la excavación sigue (RF-031-18)—, **nunca más que su capacidad**; el destino sin nada colocado no da superficie. Es la superficie que la 022 declara como su
relleno o su escombrera del periodo (RF-022-15: «la forma completa al final del periodo, no un espesor»).

**A petición** (D-13, H-20): 10 destinos × 20 periodos serían ≈ 3 GB por versión si cada estado fuera la rejilla entera. Cada estado es **la rejilla del proyecto con ``NaN`` fuera de la ventana del destino**
(≈ 1 a 4 MB comprimida; ``check_pair`` exige la misma rejilla bit a bit y el kernel excluye las celdas ``NaN``, T-3 de la 022): ``des_dst_<DMP>_<p>_<vNN>.tif`` (papel ``dump_stage``) y, por la operación,
``des_dsr_<nombre>_<vNN>`` (la tabla de los estados; papel ``dump_stage_table``) con las cifras ``des.stage_*`` por ``{"dump", "period"}``.

**El balance entra como filas**: ``design`` no importa ``reserves`` (P-2, ADR-0035). Quien llama (``bl``) pasa el nombre de la tabla ``res_bal_<código>_<vNN>``, que la operación consume **por su papel**
(``balance``) y lee por el nombre de sus columnas (:func:`balance_stage_rows`: el volumen acumulado de cada destino, ``cumulative_m3``): cambiar un K, un porcentaje o la cubicación deja obsoleto el balance
y, con él, sus estados (el balance se rehace primero). **No modifica ninguna superficie de entrada** y no declara nada (D-4).

**RF-031-24** (DIFF-031; P2): si la versión trae las excavaciones de un plan de avances de la 022 (``res_exc_`` de cada periodo), el destino que **cubre en un periodo celdas que corta la excavación de uno
posterior** da un aviso con el destino, el periodo, el periodo que corta, el área (m²), el volumen (m³) y el lugar; **sin declarar restricciones ni cambiar la excavación**. Sin plan, nada que comprobar.
**Dónde se guarda** (HT-3, decisión menor): como **filas con la columna «hallazgo»** de la tabla ``des_dsr_`` y en el resumen; sin familia nueva.

Dos maneras de usarlo: **preparar** (:func:`prepare_stage_units`, :func:`prepare_stage`: lee, rechaza y arma el :class:`~design.dump_model.StageJob`; no escribe nada), **calcular por pasos**
(:func:`stage_steps`: sin proyecto, con un ``sink`` que se lleva cada superficie; :func:`calculate_stage_steps` con el escritor, que deja cada rejilla en su temporal) y **crear**
(:func:`create_stage_steps`: la tabla, las cifras y una sola transacción), más **recalcular** (:func:`recompute_stage`, lo que llama ``store.recompute_run``) y lo que arma el trabajo de lo congelado
(:func:`frozen_stage_job`, para ``design.reproduce``). Python puro (nivel 8), con numpy; **perezoso** (RNF-001-03).
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from ..core.datasets import registry as dataset_registry
from ..core.project.model import Progress
from ..core.provenance.operations import OperationHandle, Use
from ..core.provenance.recompute import RecomputeRequest
from ..core.versions.model import Version
from ..gis.grid import Grid
from ..gis.masks import access
from ..gis.masks.compile import STEP_BUDGET_S
from ..gis.raster import Raster
from ..gis.store import StoreProject, temporary_path
from . import dump_hole, dump_store, entities, pipeline, provenance, surfaces
from . import dump_surface as surface_mod
from . import dump_domain as domain
from .dump_model import (
    DumpCode,
    DumpFinding,
    DumpJob,
    FindingCode,
    PeriodSurface,
    StageGrid,
    StageJob,
    StageOutcome,
    StageRow,
)
from .entities import EntityKind, EntityState
from .messages import DesignError
from .preview import Notice
from .road_model import Window
from .seeds import pace_progress
from .store import _STORE_PHASE, DesignWriter, OperationStart, Stored, _loaded_masks, _start, masks_steps, require_version, retire_vanished

__all__ = [
    "BALANCE_QUANTITY",
    "PreparedStage",
    "STAGE_PHASE",
    "StageCalculation",
    "StageRequest",
    "StageSink",
    "balance_period_names",
    "balance_stage_rows",
    "calculate_stage_steps",
    "compute_stage",
    "create_stage",
    "create_stage_steps",
    "frozen_stage_job",
    "prepare_stage",
    "prepare_stage_units",
    "recompute_stage",
    "requested_rows",
    "run_stage",
    "stage_calculate_steps",
    "stage_inputs",
    "stage_message",
    "stage_params",
    "stage_steps",
    "stage_table_rows",
    "stage_writer",
    "whole_stage",
    "writer_sink",
]

STAGE_PHASE = "dump_stage"
"""La fase de los pasos del estado por periodo."""
BALANCE_QUANTITY = "cumulative_m3"
"""El dato de ``res_bal_`` (columna ``quantity``) que da el volumen colocado acumulado de un destino al final de un periodo: **un contrato entre los dos paquetes** (``reserves.balance_store`` lo escribe)."""
_TABLE = re.compile(r"[A-Za-z0-9_]+")
_PLAN_PERIODS = "res_balplan_period"
"""La tabla de ``reserves`` con los periodos de los planes del balance (``plan``, ``code``, ``name``), de la que solo se leen sus nombres (:func:`balance_period_names`)."""
_REL = 1e-9
"""Lo que un volumen acumulado puede pasar de la capacidad por el redondeo de una suma (relativo): el balance coloca como mucho la capacidad y una suma de float64 puede pasarse en 10⁻¹⁶."""
_PLACE = "{:.1f}, {:.1f}"
_FIELD = "volumen acumulado del balance"

StageSink = Callable[[str, str, Window, np.ndarray], Generator[None, None, "StageGrid | None"]]
"""Lo que se lleva el estado de un destino y un periodo, ya calculado (``(destino, periodo, ventana, superficie de la ventana)``): un generador de unidades de trabajo que devuelve la
:class:`~design.dump_model.StageGrid` que escribió (o ``None``). Quien llama decide qué hace con ella: el escritor la deja en su temporal (:func:`writer_sink`), la reproducción la escribe en su carpeta de
trabajo y una prueba la guarda en memoria."""


# --- La tabla del balance (lo que ``bl`` pasa) ------------------------------------------------------------------------------------------


def balance_stage_rows(conn: sqlite3.Connection, table: str) -> tuple[tuple[str, ...], tuple[StageRow, ...]]:
    """De la tabla larga del balance ``table`` (``res_bal_<código>_<vNN>``; **papel** ``balance``) los periodos en su orden y, por destino y periodo, el volumen colocado acumulado
    (:class:`~design.dump_model.StageRow` con solo esos tres campos; RF-031-17). Se lee por **el nombre de las columnas** (``period``, ``cumulative``, ``dump``, ``quantity``, ``value``): ``design`` no
    importa ``reserves`` (P-2). Una fila sin valor (sin K, RF-031-10) **no es un volumen**: no se supone ninguno. ``ValueError`` si ``table`` no es un nombre de tabla."""
    if not isinstance(table, str) or _TABLE.fullmatch(table) is None:
        raise ValueError(f"«{table}» no es un nombre de tabla")
    periods: list[str] = []
    rows: list[StageRow] = []
    for period, cumulative, dump, quantity, value in conn.execute(f'SELECT period, cumulative, dump, quantity, value FROM "{table}" ORDER BY fid'):
        if period not in periods:
            periods.append(str(period))
        if quantity == BALANCE_QUANTITY and not cumulative and dump is not None and value is not None:
            rows.append(StageRow(str(dump), str(period), max(0.0, float(value))))
    return tuple(periods), tuple(rows)


def balance_period_names(conn: sqlite3.Connection, operation_uid: str | None) -> dict[str, str]:
    """El nombre que la persona dio a cada periodo (código → nombre) del plan del balance que calculó la operación ``operation_uid`` (UI-08; spec 031, T51; H3R-4), **para lo que se le dice**: como
    :func:`balance_stage_rows`, un contrato entre los dos paquetes (``reserves`` anota en los ajustes de ``res.balance`` el ``code`` de su plan y guarda sus periodos en ``res_balplan_period``). Un periodo sin
    nombre no entra; sin la operación, sin sus ajustes o sin la tabla, ninguno (se dirá el código: por un nombre no falla nada). Solo lee."""
    if operation_uid is None:
        return {}
    row = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (operation_uid,)).fetchone()
    try:
        found = json.loads(str(row[0])) if row is not None and row[0] else {}
    except ValueError:
        return {}
    code = found.get("code") if isinstance(found, dict) else None
    if not isinstance(code, str) or conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (_PLAN_PERIODS,)).fetchone() is None:
        return {}
    named = conn.execute(f"SELECT code, name FROM {_PLAN_PERIODS} WHERE plan = ? ORDER BY fid", (code,))
    return {str(period): str(name).strip() for period, name in named if name is not None and str(name).strip()}


# --- La petición ---------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class StageRequest:
    """Lo que se pide (RF-031-17): el ``name`` de la operación (único en la versión; da el nombre de su tabla ``des_dsr_``), el ``balance`` (el nombre del dato ``res_bal_…``, que ``bl`` da), los ``dumps``
    (códigos ``DMP-nnn``; ninguno = todos los del balance), los ``periods`` (códigos; ninguno = todos) y, si la versión tiene un plan de avances de la 022, sus ``excavations`` (``(periodo, nombre del
    dato res_exc_…)``; RF-031-24: sin ellas, nada que comprobar). Ninguna cifra minera."""

    name: str
    balance: str
    dumps: tuple[str, ...] = ()
    periods: tuple[str, ...] = ()
    excavations: tuple[tuple[str, str], ...] = ()

    def settings(self) -> dict[str, Any]:
        """Lo que la operación anota en sus ajustes (JSON, sin rutas): el nombre, el balance, lo pedido y las excavaciones (de ellos sale :meth:`from_settings`)."""
        return {"name": self.name, "balance": self.balance, "requested": {"dumps": list(self.dumps), "periods": list(self.periods)},
                "excavations": [[period, name] for period, name in self.excavations]}

    @classmethod
    def from_settings(cls, settings: Mapping[str, Any]) -> StageRequest:
        """La petición que repiten unos ajustes (:meth:`settings`). ``ValueError`` si falta el nombre o el balance, antes de tocar el proyecto."""
        if not isinstance(settings, Mapping):
            raise ValueError("los ajustes del estado de los destinos son un diccionario")
        name, balance = settings.get("name"), settings.get("balance")
        if not isinstance(name, str) or not name.strip() or not isinstance(balance, str) or not balance.strip():
            raise ValueError("los ajustes de un estado de los destinos llevan su nombre y el balance de que sale")
        requested = settings.get("requested") or {}
        return cls(name, balance, tuple(str(item) for item in requested.get("dumps", ())), tuple(str(item) for item in requested.get("periods", ())),
                   tuple((str(period), str(surface)) for period, surface in settings.get("excavations") or ()))


def _missing(asked: StageRequest, dump: str, period: str) -> DesignError:
    return DesignError(DumpCode.STAGE_BALANCE_MISSING.value, obj=f"Estado «{asked.name}»", field="balance", value=asked.balance, dump=dump, period=period)


def requested_rows(asked: StageRequest, periods: Sequence[str], rows: Sequence[StageRow], known: Sequence[str] | None = None, *,
                   names: Mapping[str, str] | None = None) -> tuple[StageRow, ...]:
    """Las filas del balance que pide ``asked`` (RF-031-17): los destinos que dice (o todos los del balance) y los periodos que dice (o todos), en el orden del balance. Un destino o un periodo **pedido** que el
    balance no da es ``des.dump_stage_balance_missing`` con el destino y el periodo (no se inventa ningún volumen); lo que no se pide expresamente y el balance no trae (un destino aún sin abrir) se omite.
    ``known``: los destinos que existen; sin ellos, los de ``rows``. ``names``: el nombre de cada periodo, para el rechazo (UI-08)."""
    named = names or {}
    codes = tuple(dict.fromkeys(row.dump for row in rows)) if known is None else tuple(known)
    wanted = asked.dumps or codes
    for period in asked.periods:
        if period not in periods:
            raise _missing(asked, wanted[0] if wanted else "—", named.get(period, period))
    for code in asked.dumps:
        if not any(row.dump == code for row in rows):
            first = (asked.periods or periods or ("—",))[0]
            raise _missing(asked, code, named.get(first, first))
    chosen = asked.periods or tuple(periods)
    return tuple(row for row in rows if row.dump in wanted and row.period in chosen)


# --- Calcular -----------------------------------------------------------------------------------------------------------------------


def whole_stage(grid: Grid, window: Window, surface: np.ndarray) -> np.ndarray:
    """La rejilla de un estado: **la del proyecto** (float64, la forma de ``grid``) con ``NaN`` fuera de la ventana del destino y ``surface`` dentro (RF-031-17; T-3 de la 022: ``check_pair`` exige la
    misma rejilla bit a bit y el kernel excluye las celdas ``NaN``). Una nueva; ``surface`` no se modifica."""
    whole = np.full(grid.shape, np.nan, dtype=np.float64)
    whole[window] = surface
    return whole


def _forward_any(steps: Iterator[Progress]) -> Generator[Progress, None, object]:
    """Deja pasar los pasos de ``steps`` y devuelve lo que lleva el último (``result``), **también si es** ``None``; cerrar el generador cierra ``steps``."""
    pending: Progress | None = None
    with closing(steps):  # type: ignore[type-var]
        for step in steps:
            if pending is not None:
                yield pending
            pending = step
    return None if pending is None else pending.result


class _Dump:
    """Lo que se calcula **una vez** de un destino para todos sus periodos: en una escombrera exterior, la envolvente única y su curva (P-5); en un relleno de hueco, la de **cada periodo de su
    apoyo**, una cada vez (la última pedida: las envolventes no se retienen todas, son decenas de MB)."""

    def __init__(self, job: DumpJob, periods: Sequence[str]) -> None:
        self.job = job
        self.periods = tuple(periods)
        self._key: str | None = None
        self._envelope: Any = None
        self._curve: tuple[Any, ...] = ()
        self._support: np.ndarray = job.support

    def hole_period(self, period: str) -> str | None:
        """El periodo del apoyo del hueco que vale para ``period`` del balance: el suyo o, si no lo tiene, **el último anterior** (un hueco que ya acabó conserva su último apoyo); ``None`` antes del primero."""
        found = self.job.periods
        if period in found:
            return period
        if period not in self.periods:
            return None
        here = self.periods.index(period)
        before = [item for item in found if item in self.periods and self.periods.index(item) <= here]
        return before[-1] if before else None

    def prepare_steps(self, period: str, budget_s: float) -> Generator[Progress, None, tuple[Any, tuple[Any, ...], np.ndarray]]:
        """La envolvente (``None`` antes de excavar), la curva de capacidad y el apoyo que valen para ``period``."""
        job, spec = self.job, self.job.spec
        key = "" if not spec.is_hole else (self.hole_period(period) or "")
        if self._key != key:
            self._envelope, self._curve, self._key = None, (), key
            if not spec.is_hole:
                cells = domain.cells_of(job)
                self._envelope = yield from pipeline.forward(surface_mod.envelope_steps(cells, job.support, job.profile, spec.metric, name=spec.name, budget_s=budget_s))
                self._curve = yield from pipeline.forward(surface_mod.capacity_curve_steps(self._envelope, max_crown_m=spec.max_crown_m, min_thickness_m=job.min_thickness_m, budget_s=budget_s))
                self._support = job.support
            elif key:
                self._support = job.hole_support(key).surface
                self._envelope = yield from _forward_any(dump_hole.hole_envelope_steps(job, key, budget_s=budget_s))
                if self._envelope is not None:
                    self._curve = yield from pipeline.forward(surface_mod.capacity_curve_steps(self._envelope, max_crown_m=spec.max_crown_m, min_thickness_m=job.min_thickness_m, period=key,
                                                                                               budget_s=budget_s))
            else:
                self._support = job.hole_supports[0].surface
        return self._envelope, self._curve, self._support


def _place(grid: Grid, window: Window, rise: np.ndarray, hit: np.ndarray) -> tuple[float, float]:
    """El lugar de lo que pisa un destino: el centro de la celda de ``hit`` donde más sube el relleno (la primera en filas), ``(x, y)`` absolutos float64."""
    masked = np.where(hit, rise, -np.inf)
    row, col = np.unravel_index(int(np.argmax(masked)), masked.shape)
    return (float(grid.west + (window[1].start + int(col) + 0.5) * grid.dx), float(grid.north - (window[0].start + int(row) + 0.5) * grid.dy))


def _over_cut(job: StageJob, dump: DumpJob, row: StageRow, window: Window, surface: np.ndarray, support: np.ndarray) -> list[DumpFinding]:
    """RF-031-24: lo que el estado ``surface`` (de ``row``, en ``window`` sobre ``support``) cubre y **corta la excavación de un periodo posterior** (``support − excavación > e``, el espesor mínimo, donde el
    destino sube más que ``e``), por periodo posterior y en su orden, **sin contar dos veces** una celda que cortan dos. Sin excavaciones, ninguno."""
    if not job.excavations:
        return []
    by_period = {item.period: item for item in job.excavations}
    thickness = dump.min_thickness_m
    ground = support[window]
    rise = surface - ground
    with np.errstate(invalid="ignore"):
        covered = rise > thickness
    taken = np.zeros(covered.shape, dtype=bool)
    found: list[DumpFinding] = []
    grid = dump.grid
    for later in job.later_periods(row.period):
        item = by_period.get(later)
        if item is None:
            continue
        with np.errstate(invalid="ignore"):
            cut = (ground - item.surface[window]) > thickness
        hit = covered & cut & ~taken
        if not bool(hit.any()):
            continue
        taken |= hit
        area = float(np.count_nonzero(hit)) * grid.cell_area
        volume = math.fsum(rise[hit].tolist()) * grid.cell_area
        place = _place(grid, window, rise, hit)
        found.append(DumpFinding(FindingCode.STAGE_OVER_CUT.value, dump.code, period=row.period, place=place, area_m2=area, volume_m3=volume, value=area,
                                 values={"dump": dump.spec.name, "period": row.period, "value": round(area, 3), "later": later, "volume": round(volume, 3), "place": _PLACE.format(*place)}))
    return found


def _drive(units: Generator[None, None, Any], budget_s: float, text: str) -> Generator[Progress, None, Any]:
    """Las unidades de ``units`` como pasos de ``budget_s`` como mucho; devuelve lo que ``units`` devuelve (también ``None``)."""
    return _forward_any(pace_progress(units, budget_s, phase=STAGE_PHASE, running=text, finished=text))


def stage_steps(job: StageJob, *, sink: StageSink | None = None, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, StageOutcome]:
    """**A13** (RF-031-17, 18 y 24): el estado de cada destino al final de cada periodo que pide ``job`` (:class:`~design.dump_model.StageJob`), por pasos de ``budget_s`` como mucho y **sin escribir nada
    en el proyecto**: por destino, su envolvente única y su curva (una vez; en un hueco, la de cada periodo), y por periodo, **la superficie al volumen acumulado** del balance (el cierre a un volumen,
    A4, sobre el apoyo del destino; el del periodo en un hueco), que se entrega al ``sink`` (:data:`StageSink`; sin él no se guarda ninguna). Un destino **sin nada colocado** no da superficie (una
    nota); **más que su capacidad** es ``des.dump_stage_over_capacity`` (y no se crea ningún estado), salvo el redondeo de una suma (10⁻⁹ relativo), que se toma por la capacidad. Con las excavaciones del
    trabajo, el destino que pisa lo que corta un periodo posterior da su hallazgo (RF-031-24). Devuelve el :class:`~design.dump_model.StageOutcome` (``StopIteration.value``) y lo lleva también el
    ``result`` del último ``Progress``. Cerrar el generador a mitad no entrega nada más; las entradas no se modifican. Un trabajo que no es un ``StageJob`` es un error del programa."""
    if not isinstance(job, StageJob):
        raise TypeError(f"el estado de unos destinos sale de un StageJob, no de {job!r}")
    order = {period: index for index, period in enumerate(job.periods)}
    wanted = [(dump, sorted((row for row in job.rows if row.dump == dump.code), key=lambda row: order[row.period])) for dump in job.dumps]
    total = sum(len(rows) for _dump, rows in wanted)
    done = 0
    rows_out: list[StageRow] = []
    grids: list[StageGrid] = []
    findings: list[DumpFinding] = []
    figures: list[Any] = []
    notices: list[Notice] = []
    yield Progress(STAGE_PHASE, 0, max(total, 1), "Preparando los estados de los destinos…")
    for dump, rows in wanted:
        if not rows:
            continue
        spec = dump.spec
        state = _Dump(dump, job.periods)
        for row in rows:
            shown = job.shown_period(row.period)  # lo que se dice lleva el nombre del periodo (T51; H3R-4); lo que se guarda, su código
            yield Progress(STAGE_PHASE, done, total, f"Calculando el estado del destino «{spec.name}» al final del periodo «{shown}»…")
            done += 1
            if row.volume_m3 <= 0.0:
                rows_out.append(row)
                notices.append(Notice("des.dump_stage_empty", {"dump": spec.name, "period": shown}))
                continue
            envelope, curve, support = yield from state.prepare_steps(row.period, budget_s)
            capacity = curve[-1].volume_m3 if curve else 0.0
            volume = row.volume_m3
            if volume > capacity * (1.0 + _REL):
                raise DesignError(DumpCode.STAGE_OVER_CAPACITY.value, obj=f"Destino «{spec.name}»", field=_FIELD, value=round(volume, 3), dump=spec.name, period=shown, capacity=round(capacity, 3))
            volume = min(volume, capacity)
            shut = yield from pipeline.forward(surface_mod.close_to_volume_steps(
                envelope, curve, volume, min_thickness_m=dump.min_thickness_m, min_crest_distance_m=spec.crest_distance(dump.profile.berm_m)[0], name=spec.name, field=_FIELD, budget_s=budget_s))
            rows_out.append(replace(row, anchor_m=shut.anchor_m, shift_m=shut.shift_m, area_m2=shut.area_m2, height_max_m=shut.height_max_m, crown_m=shut.crown_m))
            figures.extend(provenance.dump_stage_figures(dump.code, row.period, {"des.stage_volume_m3": shut.volume_m3, "des.stage_area_m2": shut.area_m2, "des.stage_height_max_m": shut.height_max_m,
                                                                                   "des.stage_crown_m": shut.crown_m}))
            if sink is not None:
                written = yield from _drive(sink(dump.code, row.period, shut.window, shut.surface), budget_s, f"Guardando el estado del destino «{spec.name}» en «{shown}»…")
                if isinstance(written, StageGrid):
                    grids.append(written)
            findings.extend(_over_cut(job, dump, row, shut.window, shut.surface, support))
            del shut, envelope
        del state
    outcome = StageOutcome(tuple(rows_out), tuple(grids), tuple(findings), tuple(figures), tuple(notices))
    yield Progress(STAGE_PHASE, total, max(total, 1), "Estados de los destinos calculados", result=outcome)
    return outcome


def compute_stage(job: StageJob, *, sink: StageSink | None = None) -> StageOutcome:
    """:func:`stage_steps` de una vez (sin ceder el hilo): el :class:`~design.dump_model.StageOutcome`. Los mismos rechazos."""
    work = stage_steps(job, sink=sink)
    while True:
        try:
            next(work)
        except StopIteration as done:
            result: StageOutcome = done.value
            return result


# --- La tabla de los estados (des_dsr_) ---------------------------------------------------------------------------------------------


Row = tuple[Any, ...]


def _real(value: float | None) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float | np.integer | np.floating) or not math.isfinite(float(value)):
        raise ValueError(f"un valor de la tabla de los estados no es un número finito: {value!r}")
    return float(value)


def stage_table_rows(outcome: StageOutcome) -> list[Row]:
    """Las filas de ``des_dsr_`` (:data:`~.store.DUMP_STAGE_COLUMNS`; RF-031-17, RF-031-24, HT-3): **una por estado**, en el orden del cálculo (el destino, el periodo, el volumen acumulado del balance, el
    volumen de la superficie, el ancla del banco parcial, su desplazamiento δ, el área, la altura máxima y la cota de coronación; los del cálculo, vacíos en un estado sin superficie) y, después, **una por
    hallazgo** de RF-031-24 con la columna ``finding`` (su código), ``later`` (el periodo que corta), el volumen y el área que pisa, su lugar y los valores de su texto en JSON. Solo depende del resultado."""
    surface = {(dict(item.scope)["dump"], dict(item.scope)["period"]): item.value for item in outcome.figures if item.key == "des.stage_volume_m3"}
    rows: list[Row] = []
    for row in outcome.rows:
        rows.append((row.dump, row.period, _real(row.volume_m3), _real(surface.get(row.key)), _real(row.anchor_m), _real(row.shift_m), _real(row.area_m2), _real(row.height_max_m),
                     _real(row.crown_m), "", "", None, None, ""))
    for item in outcome.findings:
        x, y = (None, None) if item.place is None else (_real(item.place[0]), _real(item.place[1]))
        rows.append((item.dump, item.period, _real(item.volume_m3), None, None, None, _real(item.area_m2), None, None, item.code, str(item.values.get("later", "")), x, y,
                     json.dumps(dict(item.values), sort_keys=True, ensure_ascii=False, allow_nan=False, default=dump_store._plain)))
    return rows


def stage_message(name: str, outcome: StageOutcome) -> str:
    """El mensaje de la operación al crear los estados: el nombre, cuántas superficies de cuántos destinos y los hallazgos."""
    done = [row for row in outcome.rows if row.done]
    text = f"Estado de los destinos «{name}» creado: {len(done)} superficies de {len({row.dump for row in done})} destinos en {len({row.period for row in done})} periodos"
    return text + (f"; {len(outcome.findings)} avisos de destinos que pisan una excavación posterior" if outcome.findings else "")


# --- Preparar (con proyecto) --------------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class PreparedStage:
    """Lo que se lee y se comprueba antes de calcular los estados (:func:`prepare_stage_units`): el ``job`` (:class:`~design.dump_model.StageJob`: todo lo leído y nada del proyecto), lo que anotará la
    operación (``start``), la petición (``request``), la ``version`` (la editable), los destinos preparados (``dumps``: :class:`~design.dump_store.PreparedDump`, uno por destino, con lo que **leería hoy**
    su recálculo), los periodos del balance (``periods``) y el hash de cada dato que consumirá (``start.seen``)."""

    job: StageJob
    start: OperationStart
    request: StageRequest
    version: Version
    dumps: tuple[dump_store.PreparedDump, ...]
    periods: tuple[str, ...]

    @property
    def name(self) -> str:
        return self.request.name

    @property
    def version_uid(self) -> str:
        return self.version.uid


def stage_inputs(balance: str, dumps: Sequence[Sequence[Use]], excavations: Sequence[str] = ()) -> tuple[Use, ...]:
    """Lo que consume ``des.dump_stage`` (RF-031-17, RF-031-13; RF-022-15), en su orden y sin repetir: **la tabla del balance por su papel** (``balance``), todo lo que consume cada destino (su capa de perímetros, la
    de sumideros, la superficie de partida —**la de la cadena: la del destino anterior**—, las máscaras de la versión y los apoyos de cada periodo: ``dump_store.dump_inputs``) y las excavaciones del plan de la 022
    (``excavations``: nombres de datos ``res_exc_``, como superficies). Cambiar un K deja obsoleto el balance y con él los estados; cambiar un destino o su apoyo, los estados que lo leen."""
    found: list[Use] = [Use(balance, provenance.BALANCE_ROLE)]
    for uses in dumps:
        found.extend(uses)
    found.extend(Use(name, provenance.SURFACE_ROLE) for name in excavations)
    unique: list[Use] = []
    for item in found:
        if item not in unique:
            unique.append(item)
    return tuple(unique)


def stage_params(dumps: Sequence[Sequence[str]]) -> tuple[str, ...]:
    """Los parámetros que lee ``des.dump_stage``: los de cada destino que calcula (``dump_store.dump_params``: los de su entidad, el apoyo de cada periodo, los cinco de su perfil y el espesor mínimo de
    la 012), sin repetir. Es lo que deja obsoletos los estados cuando se cambia uno."""
    return tuple(dict.fromkeys(key for keys in dumps for key in keys))


def _operation_settings(project: StoreProject, operation_uid: str | None) -> Mapping[str, Any]:
    if operation_uid is None:
        return {}
    with project.read() as conn:
        row = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (operation_uid,)).fetchone()
    return json.loads(str(row[0])) if row and row[0] else {}


def _dump_entry(registry: entities.EntityRegistry, code: str, asked: StageRequest, version: Version) -> entities.EntityEntry:
    """El destino ``code`` de la versión, calculado y vivo (``des.entity_start_unknown`` si no lo es)."""
    entry = registry.get(code)
    if entry is None or entry.record.kind != EntityKind.DUMP or entry.record.state in (EntityState.UNCALCULATED, EntityState.DISCARDED) or entry.operation_uid is None:
        raise DesignError("des.entity_start_unknown", obj=f"Destino «{code}»", field="destino", value=code, entity=code, version=version.code)
    return entry


def prepare_stage_units(project: StoreProject, asked: StageRequest, version: Version, masks: access.MaskSet, *, supersedes: str | None = None) -> Generator[None, None, PreparedStage]:
    """Las unidades (cada ``yield``, una) que preparan los estados que pide ``asked`` en la versión editable ``version`` con las máscaras al día ``masks`` (RF-031-17): el balance (``bl`` da su nombre; se
    lee **por el nombre de sus columnas**, :func:`balance_stage_rows`), los destinos que piden o los del balance, cada uno **preparado como lo prepararía su recálculo** (``dump_store.prepare_dump_units``
    con lo que dicen su operación y los parámetros vigentes de su entidad: su apoyo es la superficie de la cadena de hoy), las excavaciones del plan de la 022 si las hay (RF-031-24) y lo que anotará la
    operación. ``supersedes``: la operación hecha a la que sustituye (un recálculo). **Nada se escribe.** Rechazos: ``des.dump_stage_balance_missing`` (el balance, un destino o un periodo pedidos que
    no da), ``des.entity_start_unknown`` (un destino que no está o no está calculado) y los de la preparación de cada destino."""
    if masks.version_uid != version.uid:
        raise ValueError(f"las máscaras son de otra versión, no de {version.code}")
    registry = entities.registry(project, version.uid)
    with project.read() as conn:
        record = dataset_registry.get(conn, asked.balance, version_uid=version.uid)
        if record is None or not record.live:
            raise _missing(asked, (asked.dumps or ("—",))[0], (asked.periods or ("—",))[0])
        periods, balance_rows = balance_stage_rows(conn, record.locator)
        period_names = balance_period_names(conn, record.operation_uid)
    yield
    rows = requested_rows(asked, periods, balance_rows, names=period_names)
    codes = tuple(sorted(dict.fromkeys(row.dump for row in rows)))
    prepared: list[dump_store.PreparedDump] = []
    for code in codes:
        entry = _dump_entry(registry, code, asked, version)
        settings = _operation_settings(project, entry.operation_uid)
        found = dump_store.dump_request(settings, dump_store.dump_parameters(project, version, code), dump_store.dump_period_supports(project, version, code, settings))
        prepared.append((yield from dump_store.prepare_dump_units(project, found, version, masks, code=code, supersedes=entry.operation_uid, confirmations=dump_store.confirmed_in(settings))))
        yield
    frame = surfaces.project_frame(project)
    excavations: list[PeriodSurface] = []
    for period, name in asked.excavations:
        if period not in periods:
            raise _missing(asked, codes[0] if codes else "—", period)
        raster = yield from surfaces.read_surface_steps(project, name, version_uid=version.uid, expect=frame, role=f"excavación del periodo «{period_names.get(period, period)}»")
        excavations.append(PeriodSurface(period, np.asarray(raster.values, dtype=np.float64), name))
    if not prepared:
        raise _missing(asked, (asked.dumps or ("—",))[0], (asked.periods or periods or ("—",))[0])
    job = StageJob(tuple(item.job for item in prepared), rows, tuple(periods), tuple(excavations), period_names)
    dumps_settings = []
    for item in prepared:
        entry_settings = dict(dump_store.dump_operation_start(item.start, item.job.confirmations).settings)
        entry_settings["start_surface"] = item.start_surface
        dumps_settings.append(entry_settings)
    settings = {**asked.settings(), "dumps": dumps_settings}
    inputs = stage_inputs(asked.balance, [item.start.inputs for item in prepared], [name for _period, name in asked.excavations])
    params = stage_params([item.start.params for item in prepared])
    begun = _start(project, provenance.DUMP_STAGE, asked.name, version, masks, settings, inputs, params, supersedes)
    yield
    return PreparedStage(job, replace(begun, carry=False), asked, version, tuple(prepared), tuple(periods))


def prepare_stage(project: StoreProject, asked: StageRequest, *, version: str | None, masks: access.MaskSet | None = None, supersedes: str | None = None) -> PreparedStage:
    """:func:`prepare_stage_units` de una vez (sin ceder el hilo): la :class:`PreparedStage`, con los mismos rechazos y sin escribir nada. ``version``: la versión activa (``core.version_required`` si no hay y
    ``core.version_not_editable`` si no se edita, RF-009-21); ``masks``: las de esa versión (al día; sin ellas se cargan, compilándolas antes si faltan)."""
    found = require_version(project, version, provenance.DUMP_STAGE)
    work = prepare_stage_units(project, asked, found, _loaded_masks(project, found, masks), supersedes=supersedes)
    while True:
        try:
            next(work)
        except StopIteration as stop:
            result: PreparedStage = stop.value
            return result


# --- Calcular con el escritor y crear -----------------------------------------------------------------------------------------------


def stage_writer(project: StoreProject, prepared: PreparedStage) -> DesignWriter:
    """El escritor de la operación (``DesignWriter``, un gestor de contexto: al salir sin confirmar borra los temporales) de ``prepared``: el que recibe cada rejilla al calcularla y, al crear, lo registra todo
    en una transacción. ``des.operation_name_repeated`` si el nombre ya es de otra operación de la versión."""
    return DesignWriter(project, provenance.DUMP_STAGE, prepared.name, version=prepared.version_uid, supersedes=prepared.start.supersedes)


def writer_sink(project: StoreProject, writer: DesignWriter, grid: Grid) -> StageSink:
    """El ``sink`` de ``writer``: de cada estado hace **la rejilla del proyecto con ``NaN`` fuera de su ventana** (:func:`whole_stage`) y la deja en su temporal (``writer.grid_steps``: su hash por bandas y su
    GeoTIFF del perfil del proyecto, **sin registrar nada**), con el nombre ``des_dst_<DMP>_<periodo>_<vNN>``; da su :class:`~design.dump_model.StageGrid` (el temporal y su hash)."""

    def sink(dump: str, period: str, window: Window, surface: np.ndarray) -> Generator[None, None, StageGrid | None]:
        raster = Raster(grid, whole_stage(grid, window, surface), writer.crs, writer.vertical)
        spec = yield from writer.grid_steps(provenance.DUMP_STAGE_GRID, raster, part=f"{dump}_{period}", label=f"{dump} {period}")
        final = Path(project.root, *spec.locator.split("/"))
        assert spec.content is not None
        return StageGrid(dump, period, window, temporary_path(project, final), spec.content)

    return sink


def calculate_stage_steps(project: StoreProject, writer: DesignWriter, prepared: PreparedStage, *, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, StageOutcome]:
    """**Calcular** los estados de ``prepared`` por pasos (:func:`stage_steps`) dejando cada rejilla en su temporal por ``writer`` (:func:`writer_sink`): no registra nada en el proyecto (nada hasta
    «Crear»); cerrar el generador o el escritor a mitad borra los temporales. Devuelve el :class:`~design.dump_model.StageOutcome`."""
    outcome = yield from stage_steps(prepared.job, sink=writer_sink(project, writer, prepared.job.grid), budget_s=budget_s)
    return outcome


def create_stage_steps(project: StoreProject, writer: DesignWriter, prepared: PreparedStage, outcome: StageOutcome, *, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, Stored]:
    """**«Crear» los estados** por pasos (RF-031-17, RF-031-19; RF-015-29): prepara la tabla ``des_dsr_`` (:func:`stage_table_rows`: los estados y los hallazgos) y registra, en **una** transacción
    (``DesignWriter.commit``), la operación (sus entradas, sus parámetros y sus ajustes), **las rejillas que ya dejó el cálculo en su temporal**, la tabla y las cifras ``des.stage_*`` con su ámbito.
    Sin ninguna superficie (nada colocado), la familia de rejillas se omite. Si algo falla, o lo que consume cambió desde que se calculó (``des.input_changed``), no queda nada y el error sigue. **No
    modifica ninguna superficie de entrada.** Con un escritor reanudado (``DesignWriter.resume``: un recálculo) la operación ya empezó y ``commit`` la completa."""
    if not isinstance(outcome, StageOutcome):
        raise TypeError(f"se crea el estado de un StageOutcome, no {outcome!r}")
    yield Progress(_STORE_PHASE, 0, 1, f"Guardando el estado de los destinos «{prepared.name}»…")
    if not outcome.grids:
        writer.omit(provenance.DUMP_STAGE_GRID)
    yield from pipeline.forward(dump_store._store_steps(writer.table_steps(provenance.DUMP_STAGE_TABLE, stage_table_rows(outcome)), budget_s, "la tabla de los estados"))
    handle = writer.handle
    start = None if handle is not None else prepared.start
    yield Progress(_STORE_PHASE, 1, 1, f"Registrando el estado de los destinos «{prepared.name}»…")
    supersedes = writer.supersedes

    def retire(conn: sqlite3.Connection) -> None:
        if supersedes is not None:  # un recálculo (T45; H3-5): el estado de un destino y un periodo que ya no tienen volumen colocado no se vuelve a escribir y no puede quedar vigente
            retire_vanished(project, conn, supersedes, {spec.name for spec in writer.specs})

    return writer.commit(start, figures=outcome.figures, message=stage_message(prepared.name, outcome), before_begin=retire)


def create_stage(project: StoreProject, prepared: PreparedStage) -> tuple[StageOutcome, Stored]:
    """Calcula y crea los estados de ``prepared`` de una vez (sin ceder el hilo): el resultado del cálculo y lo guardado. Un solo escritor: si algo falla, no queda nada."""
    with stage_writer(project, prepared) as writer:
        outcome = _finish(calculate_stage_steps(project, writer, prepared))
        stored = _finish(create_stage_steps(project, writer, prepared, outcome))
    return outcome, stored


def _finish(work: Generator[Progress, None, Any]) -> Any:
    while True:
        try:
            next(work)
        except StopIteration as stop:
            return stop.value


# --- Calcular a petición de una persona (T31) ----------------------------------------------------------------------------------------

_PREPARE_PHASE = "dump_stage_prepare"
"""La fase de los pasos de leer lo que pide el estado (el balance, los destinos y las máscaras)."""


class StageCalculation:
    """Un cálculo de estados hecho y **sin registrar** (spec 031, T31; RF-031-17, RF-031-23; «Estado de los destinos…»): lo ``prepared``, su ``outcome`` (:class:`~design.dump_model.StageOutcome`) y el escritor, que
    guarda **en temporales** la rejilla de cada estado hasta que se crea o se descarta (:meth:`discard`). Mientras esté abierta (:attr:`open`) hay que crearla (:meth:`create_steps`) o descartarla; descartarla no deja
    nada. Como el resto de cálculos de ``des``, no cambia ninguna superficie de entrada ni ningún parámetro."""

    def __init__(self, project: StoreProject, writer: DesignWriter, prepared: PreparedStage, outcome: StageOutcome) -> None:
        self._project = project
        self._writer = writer
        self.prepared = prepared
        self.outcome = outcome
        self._open = True

    def __repr__(self) -> str:
        return f"<StageCalculation «{self.prepared.name}» {self.prepared.version.code} {'open' if self._open else 'closed'}>"

    @property
    def name(self) -> str:
        """El nombre de la operación."""
        return self.prepared.name

    @property
    def version(self) -> str:
        """El código de la versión en la que se crea."""
        return self.prepared.version.code

    @property
    def open(self) -> bool:
        """Si todavía se puede crear o descartar."""
        return self._open

    @property
    def message(self) -> str:
        """El mensaje de la operación (:func:`stage_message`): lo que dice «Calcular» y deja el historial."""
        return stage_message(self.prepared.name, self.outcome)

    def create_steps(self, *, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, Stored]:
        """Los pasos de **crear** el estado (:func:`create_stage_steps`): registra, en una transacción, la operación, las rejillas que ya dejó el cálculo y la tabla; el último ``Progress`` lleva lo guardado (``result``). Si
        falla o se cierra a mitad, no queda nada (se descarta). ``ValueError`` si ya no está abierta."""
        if not self._open:
            raise ValueError(f"el estado «{self.prepared.name}» ya se creó o se descartó")
        self._open = False
        try:
            stored: Stored = yield from create_stage_steps(self._project, self._writer, self.prepared, self.outcome, budget_s=budget_s)
        except BaseException as error:  # un fallo o cerrar el generador: no queda nada
            self._writer.close(error)
            raise
        self._writer.close()
        yield Progress(_STORE_PHASE, 1, 1, self.message, result=stored)
        return stored

    def discard(self) -> None:
        """**«Descartar»**: borra los temporales y no deja nada; no hace nada si ya se creó o se descartó."""
        if self._open:
            self._open = False
            self._writer.close()


def stage_calculate_steps(project: StoreProject, asked: StageRequest, *, version: str | None, masks: access.MaskSet | None = None, budget_s: float = STEP_BUDGET_S) -> Generator[Progress, None, None]:
    """**«Calcular»** los estados que pide ``asked`` en la versión ``version`` (uid o código) por pasos de ``budget_s`` como mucho (spec 031, T31; RF-031-17, RF-031-23): lee las máscaras (si no están al día, las
    compila antes, como operación propia), prepara (:func:`prepare_stage_units`) y calcula (:func:`calculate_stage_steps`) dejando cada rejilla en su temporal; el último ``Progress`` lleva la
    :class:`StageCalculation` (**solo el último** lleva un ``result``: el del cálculo no sale, T43). **No registra nada** (la operación, los datos y las cifras los escribe :meth:`StageCalculation.create_steps`); cerrar el generador a mitad (Esc) o un fallo no dejan nada, ni los
    temporales. Los rechazos son los de :func:`prepare_stage_units`; ``des.operation_name_repeated`` si el nombre ya es de otra operación."""
    found = require_version(project, version, provenance.DUMP_STAGE)
    loaded: access.MaskSet = yield from masks_steps(project, found, masks, budget_s=budget_s)
    prepared: PreparedStage = yield from pipeline.forward(pace_progress(prepare_stage_units(project, asked, found, loaded), budget_s, phase=_PREPARE_PHASE, running="Preparando los estados…",
                                                                        finished="Estados preparados", total=6))
    writer = stage_writer(project, prepared)
    try:
        # ``forward``: el paso final del cálculo lleva su ``StageOutcome`` y **no sale** (un modal toma el primer paso con resultado: H3-1); el único con resultado es el último, con la calculación
        outcome: StageOutcome = yield from pipeline.forward(calculate_stage_steps(project, writer, prepared, budget_s=budget_s))
        calculation = StageCalculation(project, writer, prepared, outcome)
    except BaseException as error:  # un fallo o cerrar el generador: no queda el temporal
        writer.close(error)
        raise
    yield Progress(STAGE_PHASE, 1, 1, calculation.message, result=calculation)


# --- Recalcular ---------------------------------------------------------------------------------------------------------------------


def run_stage(project: StoreProject, asked: StageRequest, *, version: str | None, supersedes: str | None = None, masks: access.MaskSet | None = None, budget_s: float = STEP_BUDGET_S
              ) -> tuple[OperationHandle, Generator[Progress, None, None]]:
    """Calcula y registra ``asked`` **de una vez** (spec 031, T23; RF-031-13, RF-015-16; el recálculo de lo obsoleto, :func:`~.store.recompute_run`): prepara (:func:`prepare_stage`), empieza la operación
    ``des.dump_stage`` **antes de calcular** (sustituye a ``supersedes``) con lo que lee hoy y devuelve su ``OperationHandle`` «en curso» y sus pasos, que avanza quien la llama: comprueban que los
    parámetros anotados son los leídos, calculan (:func:`calculate_stage_steps`) y completan la operación en una transacción (:func:`create_stage_steps` con el escritor reanudado). El último paso lleva lo
    guardado (:class:`~.store.Stored`). Un recálculo **no confirma por la persona** y no modifica ninguna superficie."""
    prepared = prepare_stage(project, asked, version=version, masks=masks, supersedes=supersedes)
    handle = prepared.start.begin(project)
    return handle, _stage_run(project, handle, prepared, budget_s)


def _stage_run(project: StoreProject, handle: OperationHandle, prepared: PreparedStage, budget_s: float) -> Generator[Progress, None, None]:
    with DesignWriter.resume(project, handle) as writer:
        for item in prepared.dumps:
            dump_store._check_recorded(handle, item)
        outcome: StageOutcome = yield from calculate_stage_steps(project, writer, prepared, budget_s=budget_s)
        stored: Stored = yield from create_stage_steps(project, writer, prepared, outcome, budget_s=budget_s)
        yield Progress(_STORE_PHASE, 1, 1, stage_message(prepared.name, outcome), result=stored)


def recompute_stage(request: RecomputeRequest, *, budget_s: float = STEP_BUDGET_S) -> tuple[OperationHandle, Generator[Progress, None, None]]:
    """Repite la operación ``des.dump_stage`` de ``request`` (:func:`~.store.recompute_run`; «Recalcular lo obsoleto», RF-008-26; spec 031, T23; RF-031-13, RF-015-16): la petición de sus ajustes (el nombre, el
    balance, lo pedido y las excavaciones) **con lo que leen hoy** el balance —**el vigente**: si un K lo dejó obsoleto, el balance se rehizo antes— y los destinos, resueltos de nuevo. Devuelve lo de
    :func:`run_stage`. ``TypeError`` si no es una ``RecomputeRequest``; ``ValueError`` si no es de ``des.dump_stage`` o sus ajustes no son los de su tipo (antes de tocar el proyecto)."""
    if not isinstance(request, RecomputeRequest):
        raise TypeError(f"se recalcula una RecomputeRequest, no {request!r}")
    if request.op_type != provenance.DUMP_STAGE:
        raise ValueError(f"recompute_stage repite {provenance.DUMP_STAGE}, no «{request.op_type}»")
    asked = StageRequest.from_settings(request.settings)
    project: StoreProject = request.project  # type: ignore[assignment]
    found = require_version(project, request.version, provenance.DUMP_STAGE)
    return run_stage(project, asked, version=found.uid, supersedes=request.operation_uid, budget_s=budget_s)


# --- Lo congelado (reproducir) ------------------------------------------------------------------------------------------------------


def frozen_stage_job(settings: Mapping[str, Any], balance: tuple[Sequence[str], Sequence[StageRow]], jobs: Sequence[DumpJob], excavations: Sequence[PeriodSurface] = ()) -> StageJob:
    """El :class:`~design.dump_model.StageJob` de una operación ``des.dump_stage`` con **lo congelado** (spec 031, T23; RF-009-11), sin proyecto: lo que hace :func:`prepare_stage_units` con lo ya leído.
    ``settings``: los ajustes de la operación (:meth:`StageRequest.settings`); ``balance``: los periodos y las filas de la tabla congelada del balance (:func:`balance_stage_rows`); ``jobs``: el
    ``DumpJob`` de cada destino (``dump_store.frozen_job``) y ``excavations``, las del plan de la 022. Filtra las filas por lo pedido **con la misma regla** (:func:`requested_rows`)."""
    asked = StageRequest.from_settings(settings)
    periods, rows = balance
    chosen = requested_rows(asked, periods, rows, known=[item.code for item in jobs])
    return StageJob(tuple(jobs), chosen, tuple(periods), tuple(excavations))

