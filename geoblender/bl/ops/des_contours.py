# SPDX-License-Identifier: GPL-3.0-or-later
"""Las curvas de diseño en Blender: su trabajo en segundo plano (spec 028, T15; HU-028-3; RF-028-15, RF-028-24; plan 028 §5.3
«Trabajos»; principio 7).

- :func:`register` pone en ``jobs.catalog`` los tipos de trabajo de ``design.jobs`` (``des_design_contours`` y, de la T18,
  ``des_breaklines``) que aún no están; :func:`unregister` los quita (lo que otro cambió después es suyo). Lo llama ``bl/ops/des.py``, que registra además el tipo de
  operación ``des.design_contours`` con :func:`recompute_design_contours` (``design.provenance.contour_operation_defs``) y el parámetro
  ``des.contours.index_offset_m`` (``design.params.CONTOUR_DEFINITIONS``).
- :func:`start_design_contours` empieza la operación ``des.design_contours`` («en curso», de la versión) y lanza su trabajo por el monitor
  de los trabajos (barra de estado, cancelable): la superficie que consume, copiada a ``in/`` (``gis.profile_store.surface_file``: viva o
  congelada), y los valores con que se calculan. Al terminar, **el hilo de Blender** escribe ``des_dcn_<nombre>_<vNN>`` con
  ``design.design_contours.contours_writer`` en la transacción de ``ingest_job_result``; cancelado o fallido, la operación queda así con
  su motivo y nada en el proyecto. La orden de la interfaz que la lanza («Curvas y líneas de rotura del diseño…») es de la T23.
- :func:`recompute_design_contours`: el recálculo de «Recalcular lo obsoleto» (RF-008-26), por el mismo trabajo; devuelve la operación
  nueva aún «en curso».
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from ...core.errors import GeoblenderError
from ...core.i18n import format_number, tr
from ...core.provenance.operations import OperationHandle, begin_operation
from ...design import jobs, provenance
from ...gis import jobs as gis_jobs
from ...jobs import catalog as job_catalog
from ...jobs.ingest import job_outcome
from ..scene import project_session
from . import core_provenance
from .core_provenance import error_text

if TYPE_CHECKING:  # importarlos al habilitar arrastra el recálculo (RNF-001-03): al usarlos
    from ...core.provenance.recompute import RecomputeRequest

LOGGER = logging.getLogger(__name__)
_SUCCEEDED = "succeeded"  # el final de un trabajo que terminó bien (jobs.records)
_UNDO: list[Callable[[], None]] = []

__all__ = ["recompute_design_contours", "register", "start_design_contours", "unregister"]


# --- Registro -----------------------------------------------------------------------------------


def register() -> None:
    """Registra los tipos de trabajo de ``design.jobs`` que aún no están; idempotente."""
    for info in jobs.WORKER_INFOS:
        if info.name not in job_catalog.WORKERS:
            job_catalog.register_worker(info)
            _UNDO.append(_unregister_if(info.name, info))


def unregister() -> None:
    """Quita lo que puso :func:`register`, en orden inverso; idempotente."""
    while _UNDO:
        _UNDO.pop()()


def _unregister_if(name: str, info: object) -> Callable[[], None]:
    def undo() -> None:
        if job_catalog.WORKERS.get(name) is info:  # si otro lo cambió, es suyo
            job_catalog.unregister_worker(name)

    return undo


# --- Lanzar y terminar ---------------------------------------------------------------------------


def start_design_contours(project: Any, surface: str, *, version: str, name: str | None = None, base_m: float = 0.0,
                          frozen: str | None = None, launch: Callable[..., Any] | None = None,
                          **typed: float | None) -> tuple[OperationHandle, Any]:
    """Las curvas de la superficie de diseño ``surface`` (el nombre de su dato, del proyecto o de la versión; congelada si se da
    ``frozen``) en la versión ``version`` (uid), con el nombre ``name`` (por defecto, el de la superficie) y las reglas tecleadas
    ``typed`` (``design.design_contours.contour_settings``; las demás, de los parámetros): empieza la operación y lanza su trabajo con
    ``launch`` (por defecto, ``core_provenance.launch_job``). Devuelve la operación «en curso» y el trabajo. Un rechazo de los ajustes o
    de la procedencia, sin escribir nada; si no se puede lanzar, la operación queda fallida con su motivo y el error sigue."""
    from ...design import design_contours  # al usarlo (RNF-001-03)

    settings = design_contours.contour_settings(surface if name is None else name, surface, base_m=base_m, **typed)
    provenance.dataset_name(provenance.DESIGN_CONTOURS_TABLE, settings["name"])  # un nombre sin letras ni cifras no vale
    handle = begin_operation(project, provenance.DESIGN_CONTOURS, settings=settings,
                             inputs=design_contours.contour_inputs(surface, frozen=frozen),
                             params=design_contours.contour_params(settings), executor="job_thread", version=version)
    return handle, _launch(handle, launch or core_provenance.launch_job)


def _launch(handle: OperationHandle, launch: Callable[..., Any]) -> Any:
    """Lanza el trabajo ``des_design_contours`` de la operación «en curso» ``handle`` con la superficie que consume copiada a ``in/``;
    si no se puede, la deja fallida con su motivo y el error sigue."""
    from ...design import design_contours  # al usarlos (RNF-001-03)
    from ...gis.profile_store import surface_file
    from ...gis.store import project_references

    project = handle.project
    name = str(handle.settings["name"])
    try:
        (surface,) = [item for item in handle.inputs if item.role == provenance.SURFACE_ROLE]
        path, record = surface_file(project, surface)
        if record.kind != "raster":
            raise ValueError(f"«{record.name}» es un TIN: las curvas de diseño son de una rejilla")
        crs, vertical = project_references(project)
        params: dict[str, Any] = {"name": surface.name, "crs": gis_jobs.crs_json(crs), "vertical": gis_jobs.vertical_json(vertical),
                                  **design_contours.contour_values(handle), "count": path.stat().st_size // 4}
    except BaseException as error:
        try:
            handle.fail(error_text(error))
        except Exception:  # noqa: BLE001 - el error que sigue es el de prepararlo
            LOGGER.warning("La operación «%s» (%s) sigue «en curso»", handle.op_type, handle.uid, exc_info=True)
        raise
    return launch(handle, jobs.DESIGN_CONTOURS, label=tr("Design contour lines «{name}»", name=name), params=params,
                  inputs={jobs.INPUT_SURFACE: path}, on_finish=lambda result: _finished(handle, result),
                  grace_s=jobs.CANCEL_GRACE_S)


def _finished(handle: OperationHandle, result: Any) -> None:
    """El final de ``des_design_contours``: las curvas de ``out/`` a ``des_dcn_<nombre>_<vNN>``, escritas por el hilo de Blender en la
    transacción que incorpora la operación (RF-028-24; principio 7). Si el trabajo no terminó bien, la procedencia la deja cancelada o
    fallida con el motivo de la 004 y no se escribe nada."""
    if result.state != _SUCCEEDED:
        return
    from ...design import design_contours  # al usarlo (RNF-001-03)

    name = str(handle.settings["name"])
    try:
        outcome = job_outcome(result, result.job_dir)
        lines = gis_jobs.read_contours(outcome.file(jobs.OUT_CONTOURS.role))
        write = design_contours.contours_writer(handle.project, handle, lines)
        core_provenance.ingest_job_result(handle, result, write, message=design_contours.contours_message(name, lines))
    except Exception as error:  # noqa: BLE001 - la operación queda fallida con el motivo
        reason = error_text(error)
        LOGGER.warning("La operación «%s» (%s) no se incorporó", handle.op_type, handle.uid, exc_info=error)
        try:
            handle.fail(reason)
        except (GeoblenderError, TypeError, ValueError):
            pass  # ya terminó (la dejó así la escritura) o el proyecto no se puede escribir
        core_provenance.release_job(result.job_uid)
        project_session.notify(tr("The design contour lines «{name}» have not been computed: {reason}", name=name, reason=reason))
        return
    project_session.notify(tr("Design contour lines «{name}»: {count} lines, {index} index", name=name,
                              count=format_number(len(lines), 0),
                              index=format_number(sum(1 for line in lines if line.is_index), 0)))


def recompute_design_contours(request: RecomputeRequest) -> OperationHandle:
    """El recálculo de ``des.design_contours`` (RF-008-26): las mismas curvas con la superficie vigente y los mismos ajustes, por su
    trabajo; devuelve la operación nueva, que sustituye a la antigua, aún «en curso»."""
    handle = request.begin(executor="job_thread")
    _launch(handle, core_provenance.launch_job)
    return handle
