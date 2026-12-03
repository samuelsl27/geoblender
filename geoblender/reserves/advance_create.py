# SPDX-License-Identifier: GPL-3.0-or-later
"""«Crear» los avances de un plan: registrar, escribir y completar ``res.advances`` en **una** transacción (spec 022, T31; HU-022-2; RF-022-14, 15, 25 y 26; plan 022 §2.1, §5.2.3 y §5.3.2; ADR-0034).

El homólogo, para los avances, de ``phases_store.create_phases_steps`` (T27) y de ``design.pit_store`` de la 018: con la :class:`~reserves.advance_run.AdvanceCalculation` que dejó «Calcular» (T30; **no
creable ⇒ rechazo sin escribir nada**), :func:`create_advances_steps` (y :func:`create_advances`, de una vez) registra, escribe y completa en **una** transacción
(``reserves.store.ResultWriter.deferred``) lo que se calculó:

* **el código inmutable** del plan (``{p}``, el que ya existe en ``res_plan``): los avances de un plan se crean **una vez por versión** (``res.advance_code_taken``); recalcular lo que quede obsoleto
  los repite (T32) con las mismas capas;
* **los valores del plan antes de abrir la operación y en la misma transacción** (la trampa de §2.1: ``begin_operation`` crea una fila «sin confirmar» de cada clave sin fila de versión ni de proyecto, y esa
  fila aparecería en todas las versiones): cada valor del plan (``res.plan.{p}.…``) que aún no tiene fila se escribe como fila **de la versión** (vacía, o con el valor por defecto de su definición si no admite «sin valor»), para que declararlo después deje obsoletos los
  avances; los demás valores (los perfiles de banco, el espesor mínimo, las densidades…) son del proyecto o de la versión y los trata ``begin_operation`` como a los de la 011. La operación lee todos y
  se comprueba que son **los que se calcularon** (``res.advance_param_changed``) y que el plan y lo leído siguen siendo los que se leyeron (``res.advance_input_changed``);
* **la operación** ``res.advances`` con sus entradas (``reserves.provenance.advances_inputs``: las cuatro tablas del plan, la partición de fases, la superficie de partida, la final de cada frente, las
  declaradas de relleno y escombrera, la restaurada, la capa de arranque de cada frente, los contornos fijados, la columna de materiales y sus bases), sus ajustes (``advances_settings``) y sus
  parámetros (``advances_params``: **ningún K**, P-8: cambiar uno no rehace los avances);
* **las salidas**, ya calculadas: ``res_exc_<plan>_<periodo>`` (la excavación de cada avance: **los mismos temporales que escribió «Calcular»**, instalados con ``ResultWriter.adopt_grid``, sin
  reescribir un bit; ``NaN`` fuera de la ventana del plan), ``res_mdt_<plan>_<periodo>`` (el MDT de cada avance, una superficie de la versión de la que parten las pistas por su nombre),
  ``res_pad_<plan>`` (los contornos por frente y periodo con sus fechas), ``res_arl_<plan>`` (spec 032, T32: las líneas de las rampas por guía de los avances, solo si las hay), ``res_adv_<plan>`` (:func:`advance_table_rows`: la cubicación de cada avance de la 011, las áreas «a dos estados» y los pasos del MDT,
  con el avance y el frente; **solo volúmenes y áreas, nada con K**), ``res_afn_<plan>`` (los hallazgos, solo si los hay) y ``res_apx_<plan>`` (**la capa propuesta, editable a mano en QGIS**: P-10);
* **las cifras** (:func:`plan_figures`) CALCULADO con tipo y marcas, **todas con ``{"plan": código}`` en su ámbito** (hallazgo de T28 y T29: una cifra vigente es la última de su clave y su ámbito en la
  versión, y sin el código del plan dos planes de una versión se pisarían las cifras al congelar): por frente y periodo la posición, lo alcanzado, el objetivo y la diferencia; por periodo la fecha
  de fin (días desde el inicio del plan) y los años; por fase y avance las tres áreas; por avance el neto del MDT; las de la 011 de cada avance y las de los momentos. **No crea** ``res_atn_``: la
  operación encadenada es la de la T33.

**Cancelar no deja nada** (RF-022-29): cerrar el generador antes de la transacción, o fallar durante ella, no deja ni la operación, ni las filas de los valores, ni las tablas, ni las rejillas, ni los
temporales del cálculo (se borran: tras una creación cancelada o fallida el cálculo se repite). Se rechaza **antes de escribir nada** y sin tocar el cálculo lo que no es creable
(``res.advance_not_creatable``), un proyecto en solo lectura, una versión que ya no se edita y unos avances ya creados.
"""

from __future__ import annotations

import dataclasses
import sqlite3
from collections.abc import Callable, Generator, Sequence
from contextlib import closing
from dataclasses import dataclass
from typing import Any

from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import DatasetRecord
from ..core.i18n import format_number
from ..core.params import ParameterStore, definition
from ..core.project.model import Progress
from ..core.provenance.figures import FigureSpec
from ..core.provenance.operations import Use, begin_in_transaction
from ..core.versions import store as versions_store
from ..gis.store import StoreProject
from . import advance_layer
from . import plan_store
from . import provenance as declared
from .advance_figures import OUTSIDE_SHOWN, AdvanceRow
from .advance_run import AdvanceCalculation
from .advance_store import PreparedAdvances, _require_writable, plan_sha256
from .messages import ResError
from .plan_store import read_plan
from .store import ResultWriter

__all__ = ["ACCESS_FINDINGS", "CREATE_STEPS", "K_FINDINGS", "CreatedAdvances", "advance_table_rows", "create_advances", "create_advances_steps", "plan_figures", "stage_outputs"]

CREATE_STEPS = 7
"""Los pasos de :func:`create_advances_steps` **antes** de la transacción (preparar las capas, la tabla y las rejillas): cerrar el generador en cualquiera de ellos no deja nada; el que sigue es la transacción."""
_PHASE = "advances_create"
K_FINDINGS: tuple[str, ...] = ("res.advance_capacity_deficit", "res.advance_no_capacity")
"""Los avisos de capacidad (T32): dependen de un K, que **no** es parámetro de ``res.advances`` (P-8: cambiarlo no rehace los avances); son de ``res.advance_tonnage`` (P-12, T33). Salen en lo que
enseña «Calcular» (:attr:`~reserves.advance_run.AdvanceCalculation.findings`), pero **no se escriben** en ``res_afn_`` de ``res.advances``: una capa que depende de un valor que la operación no registra no se
puede reproducir (ni se sabría obsoleta)."""
ACCESS_FINDINGS: tuple[str, ...] = ("res.advance_bench_no_access", "res.advance_turn_on_fill")
"""Los hallazgos de la accesibilidad de las pistas (T51, RF-022-21): dependen de las pistas grabadas en el MDT de cada avance y de su accesibilidad, que **no son entradas** de ``res.advances`` (una operación
que consumiera lo que se calcula sobre su propia salida no tendría fin: recalcular el avance deja obsoletas las pistas, que dejarían obsoleto el avance), y la reproducción congelada no las tiene. Salen en lo que
enseña «Calcular» (:attr:`~reserves.advance_run.AdvanceCalculation.findings`), pero **no se escriben** en ``res_afn_``, como los avisos de capacidad (:data:`K_FINDINGS`)."""


@dataclass(frozen=True, slots=True, eq=False)
class CreatedAdvances:
    """Lo que dejó :func:`create_advances`: el ``code`` inmutable del plan, su ``name``, el uid de su operación (``operation_uid``), sus salidas registradas (``records``, en el orden del tipo: las excavaciones
    y los MDT, los contornos, la tabla, los hallazgos si los hay y la capa propuesta), las cifras que registró (``figures``) y el ``calculation`` de donde sale (sus temporales ya no existen)."""

    code: str
    name: str
    operation_uid: str
    records: tuple[DatasetRecord, ...]
    figures: tuple[FigureSpec, ...]
    calculation: AdvanceCalculation


# --- Lo que se escribe --------------------------------------------------------------------------------------------------------------------


def advance_table_rows(calculation: AdvanceCalculation) -> tuple[AdvanceRow, ...]:
    """Las filas de ``res_adv_`` de ``calculation``, por avance y en el orden del plan: la cubicación de la 011 de ese avance (T22: m³ in situ por fase, banco y unidad, con el frente de cada fase), las áreas
    «a dos estados» (T23) y los pasos de la composición de su MDT con su neto (:func:`~reserves.advance_layer.mdt_rows`). **Solo volúmenes y áreas: ni toneladas ni K** (P-12). ``ValueError`` si el
    cálculo no se puede crear."""
    if not calculation.creatable or calculation.figures is None or calculation.areas is None or calculation.mdt is None:
        raise ValueError("un cálculo que no se puede crear no tiene filas")
    found: list[AdvanceRow] = []
    for period in calculation.prepared.plan.periods:
        found.extend(calculation.figures.table(period.code).rows)
        found.extend(calculation.areas.period(period.code).rows(calculation.areas.fronts))
        item = calculation.mdt.period(period.code)
        found.extend(advance_layer.mdt_rows(item.steps, item.net_m3, period.code))
    return tuple(found)


def _scoped(specs: Sequence[FigureSpec], code: str, **extra: Any) -> list[FigureSpec]:
    """Las cifras ``specs`` con el código del plan y ``extra`` en su ámbito (el de cada una manda sobre ``extra``); lo que ninguna fase cubre (``""``, en los momentos) se llama como en las tablas, «Fuera de
    los dominios»: un ámbito no puede quedar vacío."""
    return [dataclasses.replace(spec, scope={"plan": code, **extra, **{name: (OUTSIDE_SHOWN if value == "" else value) for name, value in spec.scope.items()}}) for spec in specs]


def plan_figures(calculation: AdvanceCalculation) -> tuple[FigureSpec, ...]:
    """Las cifras de ``calculation`` (RF-022-12, 14, 22 a 24 y 25; CALCULADO, todas con ``{"plan": código}`` en su ámbito; véase el módulo): por frente y periodo ``res.advance_position_m``,
    ``res.advance_reached_t`` o ``_m3`` (la magnitud del plan), ``res.advance_target_t`` o ``_m3`` y ``res.advance_diff_pct``; por periodo ``res.advance_end_date`` (los días desde el inicio del plan) y
    ``res.advance_years``; por fase y avance ``res.affected_m2``, ``res.restored_m2`` y ``res.unaffected_m2``; por avance ``res.advance_net_m3`` (el neto del MDT); las de la 011 de cada avance
    (``res.cut_m3``, ``res.unit_volume_m3``…, con el avance en su ámbito), las de los momentos (``res.stages_*``) y (spec 032, T31) las de cada rampa por guía de un avance
    (``des.pit_guide_*``, con ``{"plan", "front", "advance", "ramp"}``: ``reserves.provenance.advance_guide_figures``). ``ValueError`` si el cálculo no se puede crear."""
    outcome = calculation.outcome
    if not calculation.creatable or outcome is None or calculation.figures is None or calculation.areas is None or calculation.mdt is None:
        raise ValueError("un cálculo que no se puede crear no tiene cifras")
    code = calculation.prepared.code
    magnitude = outcome.magnitude
    found: list[FigureSpec] = []
    for result in outcome.results:
        scope = {"plan": code, "front": result.front, "advance": result.period}
        found += [FigureSpec("res.advance_position_m", result.position_m, "m", scope=scope), FigureSpec(f"res.advance_reached_{magnitude}", result.reached, magnitude, scope=scope),
                  FigureSpec(f"res.advance_target_{magnitude}", result.target, magnitude, scope=scope), FigureSpec("res.advance_diff_pct", result.diff_pct, "%", scope=scope)]
    first = outcome.dates[0].start if outcome.dates else None
    for when in outcome.dates:
        scope = {"plan": code, "advance": when.period}
        found += [FigureSpec("res.advance_end_date", float((when.end - first).days), "d", scope=scope), FigureSpec("res.advance_years", when.years, "yr", scope=scope)]
    for item in calculation.mdt.periods:
        found.append(FigureSpec("res.advance_net_m3", item.net_m3, "m3", scope={"plan": code, "advance": item.period}))
    for item in calculation.areas.periods:
        found += _scoped(item.figures(), code)
    for table in calculation.figures.tables:
        if table.volume is not None:
            found += _scoped(table.volume.figures, code, advance=table.advance)
    if calculation.moments is not None:
        found += _scoped(calculation.moments.figures(), code)
    for item in calculation.calibration.ramps if calculation.calibration is not None else ():  # spec 032, T31: las de cada rampa por guía, por avance
        found += declared.advance_guide_figures(code, item.front, item.period, item.code, item.values)
    return tuple(found)


# --- Crear --------------------------------------------------------------------------------------------------------------------------------


def create_advances_steps(project: StoreProject, calculation: AdvanceCalculation, *, name: str | None = None, decided_by: str | None = None) -> _Steps:
    """Los pasos de crear ``calculation`` (véase el módulo) en su versión: :data:`CREATE_STEPS` pasos que preparan las capas, la tabla y las rejillas **sin escribir nada** y un último ``Progress`` (hecho =
    total) con el :class:`CreatedAdvances`, que llega cuando la transacción —que escribe los valores del plan, abre la operación, instala las rejillas, escribe las tablas y las cifras y la completa— se confirmó.
    ``name`` es el nombre del plan en el mensaje (sin él, el del plan); ``decided_by``, quien decide los valores del plan que se escriben vacíos (sin él, quien tiene abierto el proyecto).

    Al llamar, **antes de escribir nada** y sin avanzar: :class:`TypeError` si no es un ``AdvanceCalculation``; ``core.read_only`` si el proyecto está en solo lectura; ``res.advance_not_creatable`` si no
    se puede crear (un frente no llegó a su objetivo, RF-022-13); ``core.version_not_editable`` si la versión ya no se edita (RF-009-21) y ``res.advance_code_taken`` si el plan ya tiene sus avances en la
    versión. Al avanzar: ``res.advance_input_changed`` y ``res.advance_param_changed`` si lo leído o un valor no es lo calculado. Cerrar el generador o fallar, antes o durante la transacción, no deja
    **nada** y borra los temporales del cálculo."""
    if not isinstance(calculation, AdvanceCalculation):
        raise TypeError(f"lo que se crea es un AdvanceCalculation, no {calculation!r}")
    prepared = calculation.prepared
    code = prepared.code
    _require_writable(project)
    if not calculation.creatable or calculation.outcome is None:
        why = calculation.reason_text() if calculation.reason is not None else "el cálculo no dio resultado"
        raise ResError("res.advance_not_creatable", obj=f"Plan «{prepared.plan.shown}»", field="avances", value=why, plan=prepared.plan.shown)
    version = prepared.version
    title = (prepared.plan.shown if name is None else str(name)).strip()
    if not title:
        raise ValueError("el nombre de un plan no puede quedar en blanco")
    with project.read() as conn:
        versions_store.require_editable(conn, version.uid)
        taken = dataset_registry.get(conn, declared.dataset_name(declared.ADVANCE_TABLE, code), version_uid=version.uid)
    if taken is not None and taken.live:
        raise ResError("res.advance_code_taken", obj=f"Plan «{prepared.plan.shown}»", field="código", value=code, version=version.code)
    return _Steps(_create_steps(project, calculation, title, decided_by), calculation)


class _Steps:
    """Los pasos de crear (un iterador): cerrarlos —también antes del primero, que en un generador no ejecutaría nada— borra los temporales del cálculo (RF-022-29)."""

    def __init__(self, steps: Generator[Progress, None, None], calculation: AdvanceCalculation) -> None:
        self._steps = steps
        self._calculation = calculation

    def __iter__(self) -> _Steps:
        return self

    def __next__(self) -> Progress:
        return next(self._steps)

    def close(self) -> None:
        """Cierra los pasos (la operación no queda abierta ni se escribe nada) y borra lo que quedara del cálculo."""
        try:
            self._steps.close()
        finally:
            self._calculation.discard()


def create_advances(project: StoreProject, calculation: AdvanceCalculation, *, name: str | None = None, decided_by: str | None = None) -> CreatedAdvances:
    """:func:`create_advances_steps` de una vez: lo que creó."""
    last: Progress | None = None
    steps = create_advances_steps(project, calculation, name=name, decided_by=decided_by)
    try:
        for last in steps:
            pass
    finally:
        steps.close()  # type: ignore[attr-defined]
    if last is None or not isinstance(last.result, CreatedAdvances):  # inalcanzable: el último paso lleva el resultado
        raise RuntimeError("crear los avances no dio un resultado")
    return last.result


def _drive(steps: Generator[float, None, Any], tick: Progress) -> Generator[Progress, None, Any]:
    """Los pasos de ``steps`` (cada uno, una unidad de trabajo) como pasos de la barra, siempre en ``tick``; devuelve lo que devuelve ``steps``; cerrarlo lo cierra."""
    with closing(steps):
        while True:
            try:
                next(steps)
            except StopIteration as stop:
                return stop.value
            yield tick


def _create_steps(project: StoreProject, calculation: AdvanceCalculation, title: str, decided_by: str | None) -> Generator[Progress, None, None]:
    prepared = calculation.prepared
    outcome = calculation.outcome
    assert outcome is not None and calculation.calibration is not None
    request = prepared.request
    plan = prepared.plan
    code = prepared.code
    version = prepared.version
    srs = prepared.crs_epsg
    label = f"«{title}» {version.code}"
    total = CREATE_STEPS
    try:
        yield Progress(_PHASE, 0, total, f"Preparando los contornos de los avances «{title}»…")
        with ResultWriter.deferred(project, declared.ADVANCES, version_uid=version.uid) as out:
            yield from stage_outputs(out, calculation, title)
            yield Progress(_PHASE, 5, total, "Comprobando lo leído antes de registrar…")
            figures = plan_figures(calculation)
            settings = declared.advances_settings(
                code=code, name=title, partition=request.partition, start=request.start, restored=request.restored, start_field=request.start_field, contours=request.contours,
                contour_front_field=request.contour_front_field, contour_period_field=request.contour_period_field, magnitude=outcome.magnitude, sha256=dict(prepared.sha256),
                point_scale=prepared.job.point_scale, ramp_names=prepared.ramp_names)
            inputs = _inputs(project, prepared)
            keys = declared.advances_params(prepared.keys)

            def before_begin(conn: sqlite3.Connection) -> None:
                found = read_plan(project, code, version=version.uid, conn=conn)  # antes de escribir nada: el plan es el que se leyó al preparar
                if found is None or plan_sha256(found) != prepared.sha256["plan"]:
                    raise ResError("res.advance_input_changed", obj=f"Plan «{plan.shown}»", field="plan", value=plan.shown)
                _write_values(project, prepared, title, decided_by, conn)

            def start(conn: sqlite3.Connection) -> Any:
                handle = begin_in_transaction(conn, project, declared.ADVANCES, settings=settings, inputs=inputs, params=keys, executor="blender", version=version.uid)
                _check_recorded(handle, prepared)
                return handle

            yield Progress(_PHASE, 6, total, f"Registrando los avances «{title}»…")
            message = (f"Avances «{title}» ({code}) de la versión {version.code}: {len(plan.periods)} periodos, {len(plan.fronts)} frentes, "
                       f"{format_number(sum(item.volume_m3 for item in outcome.steps if item.step == 'excavation'), 0)} m³ excavados, {len(written_findings(calculation))} hallazgos")
            records = out.commit(figures=figures, message=message, start=start, before_begin=before_begin)
            operation_uid = out.handle.uid if out.handle is not None else ""
        yield Progress(_PHASE, total, total, f"Avances «{title}» creados", result=CreatedAdvances(code, title, operation_uid, records, figures, calculation))
    finally:
        calculation.discard()  # lo que no se instaló (cancelar o fallar) y la carpeta del cálculo; tras instalarlo no queda ninguno


def written_findings(calculation: AdvanceCalculation) -> tuple[Any, ...]:
    """Los hallazgos de ``calculation`` que escribe ``res.advances`` en ``res_afn_``: todos menos los avisos de capacidad (:data:`K_FINDINGS`) y los de la accesibilidad de las pistas (:data:`ACCESS_FINDINGS`)."""
    return tuple(item for item in calculation.findings if item.code not in K_FINDINGS and item.code not in ACCESS_FINDINGS)


def stage_outputs(out: ResultWriter, calculation: AdvanceCalculation, title: str, *, scale: Callable[[int], int] = lambda step: step, total: int = CREATE_STEPS) -> Generator[Progress, None, None]:
    """Prepara en ``out`` **sin escribir nada** las salidas de ``calculation`` (spec 022, T31 y T32): los contornos, la capa propuesta (**editable**), los hallazgos que escribe ``res.advances``
    (:func:`written_findings`; solo si los hay), las líneas de sus rampas por guía (``res_arl_``, spec 032, T32; solo si las hay), la tabla de los avances y las rejillas ya escritas (adoptadas, no reescritas), con un ``Progress`` tras cada una (de 1 a 4; ``scale`` lleva el paso al
    ``done`` que se da, de 0 a ``total``). Lo mismo al crear (``out`` diferida) y al recalcular (``out`` con la operación abierta, ``reserves.advance_recompute``), que solo cambian la escala del avance."""
    prepared = calculation.prepared
    outcome = calculation.outcome
    assert outcome is not None and calculation.calibration is not None
    code = prepared.code
    srs = prepared.crs_epsg
    label = f"«{title}» {prepared.version.code}"
    contours = advance_layer.contour_rows(prepared.job, calculation.calibration, outcome)
    out.layer(declared.ADVANCE_CONTOURS, code, lambda conn, table: advance_layer.write_contour_layer(conn, table, contours, srs_id=srs, label=label))
    yield Progress(_PHASE, scale(1), total, "Preparando la capa propuesta (editable)…")
    out.layer(declared.ADVANCE_PROPOSAL, code, lambda conn, table: advance_layer.write_proposal_layer(conn, table, advance_layer.proposal_rows(contours), srs_id=srs, label=label), editable=True)
    yield Progress(_PHASE, scale(2), total, "Preparando los hallazgos…")
    kept = written_findings(calculation)
    if kept:
        findings = advance_layer.finding_rows(kept)
        out.layer(declared.ADVANCE_FINDINGS, code, lambda conn, table: advance_layer.write_finding_layer(conn, table, findings, srs_id=srs, label=label))
    ramps = advance_layer.ramp_rows(prepared.job, calculation.calibration)
    if ramps:  # spec 032, T32: las líneas de las rampas por guía de los avances, solo si las hay
        out.layer(declared.ADVANCE_RAMPS, code, lambda conn, table: advance_layer.write_ramp_layer(conn, table, ramps, srs_id=srs, label=label))
    yield Progress(_PHASE, scale(3), total, "Preparando la tabla de los avances…")
    yield from _drive(out.advance_table_steps(code, advance_table_rows(calculation)), Progress(_PHASE, scale(3), total, "Preparando la tabla de los avances…"))
    yield Progress(_PHASE, scale(4), total, "Preparando las excavaciones y los MDT…")
    for grid in outcome.grids:
        family = declared.ADVANCE_EXCAVATION if grid.role == "excavation" else declared.ADVANCE_SURFACE
        out.adopt_grid(family, f"{code}_{grid.period}", grid.path, grid.digest)


def _inputs(project: StoreProject, prepared: PreparedAdvances) -> tuple[Use, ...]:
    """Lo que consume la operación (:func:`~reserves.provenance.advances_inputs`): las tablas del plan que existen, la partición, las superficies, las capas de arranque, los contornos y la columna."""
    with project.read() as conn:
        tables = tuple(Use(table, plan_store.ROLES[table]) for table in plan_store.TABLES if dataset_registry.get(conn, table) is not None)
    plan = prepared.plan
    return declared.advances_inputs(plan_tables=tables, partition=prepared.partition_dataset, surfaces=prepared.surfaces, front_layers={front.code: str(front.start) for front in plan.fronts},
                                    contours=prepared.request.contours, column=prepared.job.column, guides=prepared.guides)


def _write_values(project: StoreProject, prepared: PreparedAdvances, title: str, decided_by: str | None, conn: sqlite3.Connection) -> None:
    """Lo que va **antes de abrir la operación**, en su transacción (la trampa de §2.1): cada valor del plan (``res.plan.{p}.…``) que no tiene fila ni de la versión ni del proyecto, como fila de la
    versión: **vacía** si admite «sin valor» (las reglas de las pistas, el ángulo…) y con el valor por defecto de su definición si no (la magnitud, la tolerancia…). Lo que viene del proyecto o ya es de
    la versión se deja como está, y los demás valores (perfiles, umbrales, densidades) los trata ``begin_operation`` como a los de la 011."""
    version = prepared.version
    parameters = ParameterStore(project)
    who = decided_by or project.session.user_host
    reason = f"Valores del plan «{title}» ({prepared.code}) al crear sus avances"
    for key in prepared.plan.values():
        if parameters.get(key, version=version.uid, conn=conn) is not None or prepared.values.get(key) is not None:
            continue
        declared_def = definition(key)
        value = _initial(key)
        origin = "Valor por defecto de su definición al crear" if value is not None else "Sin valor al crear"
        parameters.create(conn, key, value, kind="HIPÓTESIS" if declared_def is None else str(declared_def.kind), source=f"{origin} los avances del plan «{title}»",
                          source_kind="person" if declared_def is None else str(declared_def.source_kind), decided_by=who, reason=reason, version=version.uid)


def _initial(key: str) -> Any:
    """El valor con que se escribe la fila de la versión de un valor del plan que no tenía ninguna: ninguno si admite «sin valor»; si no, el de su definición (la magnitud, la tolerancia…)."""
    declared_def = definition(key)
    if declared_def is None or declared_def.allow_empty:
        return None
    return declared_def.default


def _expected(prepared: PreparedAdvances, key: str) -> Any:
    """El valor que se calculó de ``key``: el de su fila, o —si no tiene— el de su definición (no en los valores del plan, que sin fila están sin declarar)."""
    row = prepared.values.get(key)
    if row is not None:
        return row.value
    if key in prepared.plan.values():
        return _initial(key)
    declared_def = definition(key)
    return None if declared_def is None else declared_def.default


def _check_recorded(handle: Any, prepared: PreparedAdvances) -> None:
    """Lo que anotó la operación al empezar es lo que leyó la preparación (la trampa de §2.1): los valores (``res.advance_param_changed``) y el contenido de los datos leídos
    (``res.advance_input_changed``); si algo cambió entre las dos cosas, el resultado ya no le corresponde."""
    for param in handle.params:
        wanted = _expected(prepared, param.key)
        if param.value != wanted:
            raise ResError("res.advance_param_changed", obj=f"Valor «{param.key}»", field="valor", value=param.key, was=wanted, now=param.value)
    for item in handle.inputs:
        if item.name in prepared.seen and item.content_sha256 != prepared.seen[item.name]:
            raise ResError("res.advance_input_changed", obj=f"Dato «{item.name}»", field="contenido", value=item.name)
