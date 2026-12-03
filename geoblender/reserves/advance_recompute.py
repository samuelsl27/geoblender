# SPDX-License-Identifier: GPL-3.0-or-later
"""Repetir los avances de un plan: recalcular, el contorno fijado a mano y las pistas sobre el MDT de un avance (spec 022, T32; HU-022-2 y HU-022-3; RF-022-09, 14, 17 y 25; RF-008-26; plan 022 §2.1,
§5.2.3 y §5.3.2; ADR-0034).

El homólogo, para los avances, de ``phases_store.recompute_phases`` (T28) y de lo que hacen las pistas de la 017: «Recalcular lo obsoleto» (la 008) repite ``res.advances`` con
:func:`recompute_advances` (que ``reserves.store.recompute_run`` delega aquí y registra ``bl/ops/res.py``):

* **Lee lo vivo** (:func:`~reserves.advance_store.prepare_advances`): el plan, la partición, las superficies, la columna de materiales, los perfiles, los valores resueltos de nuevo en su versión, las capas de
  arranque y la de contornos fijados; sale de los **ajustes** de la operación lo que eligió la persona (:func:`request_of_settings`: el código del plan, la partición, la partida, la restaurada, el campo del arranque y los
  contornos con sus campos).
* **Sustituye** a la operación anterior en la revisión abierta de **su** versión (``supersedes``) con **el mismo código** de plan, las mismas capas y rejillas (los mismos nombres: ``res_exc_<p>_<k>``,
  ``res_mdt_<p>_<k>``, ``res_pad_<p>``, ``res_adv_<p>``, ``res_afn_<p>`` y ``res_apx_<p>``) y las cifras de hoy con el código del plan en su ámbito (``reserves.advance_create.plan_figures``, **la misma
  función**: lo repetido es lo creado). Se abre antes de calcular (el contrato de ``recompute_run``: devuelve su ``OperationHandle`` «en curso») y **no escribe ningún parámetro** (los valores del plan ya son
  filas de su versión desde que se crearon los avances). Un recálculo que ya no se puede crear (un frente agota su dominio: RF-022-13) falla con ``res.advance_not_creatable`` **sin tocar** la operación anterior.
* **Cambiar la producción, una duración, un reparto, un perfil, una superficie de entrada, la columna o una densidad deja obsoletas las fechas, los avances, las superficies y las cifras con su causa**
  por el grafo de la 008, sin regla nueva: esas son entradas y parámetros de la operación. **Cambiar un K, no**: no es parámetro de ``res.advances`` (P-8; solo lo será de
  ``res.advance_tonnage``, T33).

**El contorno fijado a mano sobre la propia capa propuesta (RF-022-14; decisión de T32).** Una operación no puede consumir un dato que ella misma crea (T31, decisión 4) ni, si lo hiciera después, sería
reproducible: si la capa que se edita fuera a la vez entrada y salida de la misma operación, el dato que se congela sería el nuevo y no el que se consumió. Lo que hace el recálculo es **tomar de la propia
``res_apx_`` los contornos que la persona corrigió** (:func:`~reserves.advance_store.edited_contours`: los de un frente y periodo cuya geometría ya no es la que escribió la operación, que también la dejó,
idéntica y no editable, en ``res_pad_``) y **fijarlos**: ese avance se da en el polígono editado (la escalera, medida desde su borde), con su diferencia con el objetivo (%), y los posteriores se recalibran
para que el acumulado vuelva a su objetivo (D-9). El polígono fijado **viaja en los ajustes de la operación** (:func:`fixed_settings`: JSON exacto; son datos de la operación, como los cinco datos de cada fase
en las fases), con su hash en ``sha256["hand_fixed"]``: así se **reproduce** sin proyecto y **se conserva** en los recálculos siguientes (:func:`fixed_from_settings`), y a mano manda sobre lo que diga una capa
de contornos fijados del mismo frente y periodo. La capa propuesta que deja el recálculo es **su** resultado (ya no la edición: no vuelve a fijar nada que no se vuelva a editar). **Qué lo dispara**: editar lo
que escribió la operación no la deja obsoleta (el grafo no cuenta como cambio lo que la operación escribió: ``dataset.uid not in written``), así que lo repite quien **recalcula** (la orden «Recalcular»
sobre el plan; «Recalcular lo obsoleto» lo toma también si el plan se repite por otra causa). Un contorno fijado a mano no se suelta: para volver a calibrarlo hay que empezar de otro plan.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing
from typing import Any

import numpy as np

from ..core.project.model import Progress
from ..core.provenance.operations import Executor, OperationHandle, begin_operation
from ..core.provenance.recompute import RecomputeRequest
from ..design import provenance as design_provenance
from ..design.entities import chain_tail_surfaces
from ..gis.store import StoreProject
from . import advance_store
from . import provenance as declared
from .advance_create import CreatedAdvances, _check_recorded, _inputs, plan_figures, stage_outputs, written_findings
from .advance_run import AdvanceCalculation, advance_calculate_steps
from .advance_store import AdvanceRequest, PreparedAdvances
from .messages import ResError
from .plan_model import FixedAdvance, Plan
from .polygons import Polygon
from .store import ResultWriter
from .volumes import STEP_BUDGET_S

__all__ = ["advance_tail", "fixed_from_settings", "fixed_settings", "recompute_advances", "request_of_settings"]

_CALCULATING = 90
"""Del avance de un recálculo (de 100), lo que ocupa calcular; el resto, preparar y escribir las salidas."""
_TOTAL = 100
_PHASE = "advances_recompute"


# --- Lo que repite un recálculo -----------------------------------------------------------------------------------------------------------


def request_of_settings(settings: Mapping[str, Any]) -> AdvanceRequest:
    """La petición que repiten los ajustes de una operación ``res.advances`` (``reserves.provenance.advances_settings``): el código del plan, la partición de fases, la superficie de partida, la restaurada, el
    campo de las capas de arranque, la capa de contornos fijados y sus campos de frente y de periodo. Lo que repite quien recalcula y quien reproduce. ``ValueError`` si faltan o no son los de unos avances."""
    if not isinstance(settings, Mapping):
        raise ValueError("los ajustes de res.advances son un diccionario")
    for key in ("code", "partition", "start"):
        if not isinstance(settings.get(key), str) or not str(settings[key]).strip():
            raise ValueError(f"los ajustes de res.advances llevan «{key}»")
    optional = {key: settings.get(key) for key in ("restored", "start_field", "contours")}
    fields = {key: settings[key] for key in ("contour_front_field", "contour_period_field") if isinstance(settings.get(key), str) and str(settings[key]).strip()}
    return AdvanceRequest(plan=settings["code"], partition=settings["partition"], start=settings["start"], **optional, **fields)


# --- Los avances fijados a mano, en los ajustes ------------------------------------------------------------------------------------------


def fixed_settings(fixed: Sequence[FixedAdvance]) -> list[dict[str, Any]]:
    """Los avances fijados a mano ``fixed`` como los guardan los ajustes de la operación (``reserves.provenance.advances_settings``): por frente y periodo, en ese orden, sus polígonos con todos sus anillos
    (el exterior y los huecos, abiertos) como listas de ``[x, y]``. JSON **exacto**: un float64 vuelve igual de su ``repr``."""
    return [{"front": item.front, "period": item.period, "polygons": [[np.asarray(ring, dtype=np.float64).tolist() for ring in polygon.rings] for polygon in item.polygons]}
            for item in sorted(fixed, key=lambda value: (value.front, value.period))]


def fixed_from_settings(settings: Mapping[str, Any], plan: Plan) -> tuple[FixedAdvance, ...]:
    """Los avances fijados a mano que guardan los ``settings`` de una operación (:func:`fixed_settings`) **que siguen valiendo** en ``plan``: los de un frente y un periodo que el plan aún tiene, en el
    orden del plan; cada uno con sus polígonos exactos. Sin ninguno guardado, ``()``. ``ValueError`` si lo guardado no tiene esa forma."""
    saved = settings.get("fixed")
    if not saved:
        return ()
    if not isinstance(saved, Sequence) or isinstance(saved, str):
        raise ValueError("los avances fijados de los ajustes de res.advances son una lista")
    fronts = {front.code: number for number, front in enumerate(plan.fronts)}
    periods = {period.code: number for number, period in enumerate(plan.periods)}
    found: list[tuple[int, int, FixedAdvance]] = []
    fid = 0
    for item in saved:
        if not isinstance(item, Mapping) or not isinstance(item.get("front"), str) or not isinstance(item.get("period"), str) or not item.get("polygons"):
            raise ValueError("un avance fijado de los ajustes de res.advances lleva su frente, su periodo y sus polígonos")
        if item["front"] not in fronts or item["period"] not in periods:
            continue
        polygons = []
        for rings in item["polygons"]:
            fid += 1
            polygons.append(Polygon(fid, "", tuple(np.asarray(ring, dtype=np.float64) for ring in rings)))
        found.append((fronts[item["front"]], periods[item["period"]], FixedAdvance(item["front"], item["period"], tuple(polygons))))
    return tuple(entry for _front, _period, entry in sorted(found, key=lambda value: (value[0], value[1])))


# --- Recalcular -------------------------------------------------------------------------------------------------------------------------------


def recompute_advances(request: RecomputeRequest, *, budget_s: float = STEP_BUDGET_S) -> tuple[OperationHandle, Iterator[Progress]]:
    """Repite la operación ``res.advances`` de ``request`` («Recalcular lo obsoleto», RF-008-26; :func:`~reserves.store.recompute_run`; spec 022, T32; RF-022-25, RF-022-14, RF-009-05): prepara con lo
    **vivo** (:func:`~reserves.advance_store.prepare_advances`: el plan con sus valores, la partición, las superficies, la columna, los perfiles y las capas de arranque y de contornos, y los avances
    fijados a mano: los que guardan los ajustes y los que la persona corrigió en ``res_apx_`` desde entonces), empieza la operación nueva, que **sustituye** a la anterior en la revisión abierta de su
    versión con **el mismo código** y los ajustes de hoy, y devuelve su ``OperationHandle`` «en curso» y sus pasos, que avanza quien la llama: calcular
    (:func:`~reserves.advance_run.advance_calculate_steps`), escribir en las **mismas** capas y rejillas y completar, en una transacción. El último ``Progress`` lleva el
    :class:`~reserves.advance_create.CreatedAdvances`. **No escribe ningún parámetro** y no confirma nada por la persona.

    Al llamar, **sin empezar nada**: ``TypeError`` si no es una ``RecomputeRequest``; ``ValueError`` si no es de ``res.advances``, sus ajustes no lo son o falta la versión; los rechazos de preparar
    (``res.advance_param_missing`` si un valor ya no tiene valor, una superficie o una capa que ya no están, ``core.version_not_editable``…) y los de ``begin_operation``. Al avanzar: los del cálculo,
    ``res.advance_input_changed`` y ``res.advance_param_changed`` si lo leído o un valor cambió desde que empezó, y ``res.advance_not_creatable`` si con lo de hoy ya no se puede crear; en todos, la
    operación queda «fallida» o «cancelada» (cerrar los pasos) sin dejar nada y **la anterior intacta**."""
    if not isinstance(request, RecomputeRequest):
        raise TypeError(f"se recalcula una RecomputeRequest, no {request!r}")
    if request.op_type != declared.ADVANCES:
        raise ValueError(f"recompute_advances repite {declared.ADVANCES}, no «{request.op_type}»")
    if not request.version:
        raise ValueError("unos avances son de una versión: la petición de recalcular lleva su uid")
    project: StoreProject = request.project  # type: ignore[assignment]
    settings = request.settings
    asked = request_of_settings(settings)
    title = str(settings.get("name") or asked.plan).strip() or asked.plan
    version = str(request.version)

    def by_hand(plan: Plan) -> tuple[FixedAdvance, ...]:
        return (*fixed_from_settings(settings, plan), *advance_store.edited_contours(project, version, asked.plan, plan))

    prepared = advance_store.prepare_advances(project, asked, version=version, point_scale=settings.get("point_scale"), hand_fixed=by_hand)
    from . import advance_access  # al usarlo: este módulo importa advance_recompute (advance_tail)

    prepared = advance_access.attach_access(project, prepared)  # RF-022-21 (T51): las pistas de los MDT y su accesibilidad, solo leídas: no son entradas de la operación
    steps = advance_calculate_steps(prepared, budget_s=budget_s)
    wanted = declared.advances_settings(
        code=asked.plan, name=title, partition=asked.partition, start=asked.start, restored=asked.restored, start_field=asked.start_field, contours=asked.contours,
        contour_front_field=asked.contour_front_field, contour_period_field=asked.contour_period_field, magnitude=prepared.plan.effective_magnitude, sha256=dict(prepared.sha256),
        point_scale=prepared.job.point_scale, fixed=fixed_settings(prepared.hand_fixed), ramp_names=prepared.ramp_names)
    handle = begin_operation(project, declared.ADVANCES, executor=Executor.BLENDER, settings=wanted, inputs=_inputs(project, prepared), params=declared.advances_params(prepared.keys),
                             group_uid=request.group_uid, supersedes=request.operation_uid, version=prepared.version.uid)
    return handle, _recompute_steps(project, handle, prepared, steps, title)


def _recompute_steps(project: StoreProject, handle: OperationHandle, prepared: PreparedAdvances, steps: Iterator[Progress], title: str) -> Iterator[Progress]:
    calculation: AdvanceCalculation | None = None
    try:
        with closing(steps), ResultWriter(project, handle) as out:
            _check_recorded(handle, prepared)
            for step in steps:
                if isinstance(step.result, AdvanceCalculation):
                    calculation = step.result
                else:
                    yield Progress(step.phase, step.done * _CALCULATING // max(step.total, 1), _TOTAL, step.message)
            if calculation is None:  # inalcanzable: el último paso lleva el resultado
                raise RuntimeError("el cálculo no dio un resultado")
            if not calculation.creatable or calculation.outcome is None:
                why = calculation.reason_text() if calculation.reason is not None else "el cálculo no dio resultado"
                raise ResError("res.advance_not_creatable", obj=f"Plan «{prepared.plan.shown}»", field="avances", value=why, plan=prepared.plan.shown)

            def scale(step: int) -> int:
                return _CALCULATING + step * (_TOTAL - _CALCULATING) // 6

            yield from stage_outputs(out, calculation, title, scale=scale, total=_TOTAL)
            figures = plan_figures(calculation)
            outcome = calculation.outcome
            message = (f"Avances «{title}» ({prepared.code}) de la versión {prepared.version.code}, recalculados: {len(prepared.plan.periods)} periodos, {len(prepared.plan.fronts)} frentes, "
                       f"{len(written_findings(calculation))} hallazgos" + (f", {len(prepared.hand_fixed)} fijados a mano" if prepared.hand_fixed else "") + f" ({outcome.magnitude})")
            records = out.commit(figures=figures, message=message)
    finally:
        if calculation is not None:
            calculation.discard()
    yield Progress(_PHASE, _TOTAL, _TOTAL, f"Avances «{title}» recalculados", result=CreatedAdvances(prepared.code, title, handle.uid, records, figures, calculation))


# --- Las pistas sobre el MDT de un avance (RF-022-17) ---------------------------------------------------------------------------------------


_CHAIN_LIMIT = 256
"""Las superficies que se siguen hacia atrás como mucho al buscar de dónde parte una cadena (contra un ciclo roto)."""
_START_OF = (
    "SELECT d.uid, d.name FROM gb_dataset AS w JOIN gb_operation_io AS io ON io.operation_uid = w.operation_uid AND io.direction = 'in' AND io.item_kind = 'dataset' AND io.role = ? "
    "JOIN gb_dataset AS d ON d.uid = io.item_uid WHERE w.uid = ?")


def _starts_at(conn: Any, surface: str, mdt: str) -> bool:
    """Si la cadena de entidades que acaba en la superficie surface (uid) parte, siguiendo hacia atrás la superficie de partida de cada una (papel surface), del dato mdt (por su nombre)."""
    current = surface
    for _ in range(_CHAIN_LIMIT):
        found = conn.execute(_START_OF, (design_provenance.SURFACE_ROLE, current)).fetchone()
        if found is None:
            return False
        if str(found[1]) == mdt:
            return True
        current = str(found[0])
    return False


def advance_tail(project: StoreProject, version: str, plan: str, period: str) -> str:
    """**El MDT del avance con pistas** (RF-022-17; spec 022, T32; ADR-0034): el nombre de la **última superficie de la cadena de entidades** que parte del MDT res_mdt_<plan>_<periodo> del avance
    period del plan plan en la versión version (uid o código): la de la última pista (o plataforma) que se grabó sobre él y sobre las que se grabaron encima; **el propio MDT si ninguna entidad
    parte de él**. De cada superficie parte una sola entidad (des.entity_start_taken: dos pistas no parten del mismo MDT), así que hay a lo sumo una cadena. Solo lee: usa la lista de últimas superficies
    de las cadenas de la 015 (design.entities.chain_tail_surfaces: una entidad sin calcular o descartada no cuenta) y el grafo de la 008 (qué superficie consumió cada una con el papel de partida).
    VersionError si la versión no existe."""
    mdt = declared.dataset_name(declared.ADVANCE_SURFACE, f"{plan}_{period}")
    with project.read() as conn:
        for tail in chain_tail_surfaces(conn, version):
            if _starts_at(conn, tail, mdt):
                found = conn.execute("SELECT name FROM gb_dataset WHERE uid = ?", (tail,)).fetchone()
                return str(found[0])
    return mdt
