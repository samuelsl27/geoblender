# SPDX-License-Identifier: GPL-3.0-or-later
"""Las líneas de rotura del diseño en Blender: su trabajo en segundo plano (spec 028, T18; HU-028-3; RF-028-16, RF-028-24; plan 028
§5.3 «Trabajos»; principio 7).

- :func:`start_breaklines` empieza la operación ``des.breaklines`` («en curso», de la versión; sus ajustes y sus entradas, los de
  ``design.breaklines.breakline_request``: las cortas, las bermas —también las de una cantera de la 014, al vuelo—, las pistas y, si se
  piden, los bordes, T19; lee los umbrales de D-5, ``des.breaklines.*``, T20) y lanza
  su trabajo ``des_breaklines`` (``design.jobs``) por el monitor de los trabajos (barra de estado, cancelable). **El hilo de Blender lee**
  lo que usan las fuentes (``design.breaklines.read_breakline_sources``, con los umbrales que leyó la operación: va en la petición y como
  arrays de ``in/``) y copia a ``in/`` la
  superficie que consume (viva o congelada) y su rejilla de bermas; **el trabajo calcula** sin abrir el proyecto. Al terminar, **el hilo de
  Blender escribe** ``des_dbk_<nombre>_<vNN>`` con ``design.breaklines.breaklines_writer`` en la transacción de ``ingest_job_result``;
  cancelado o fallido, la operación queda así con su motivo y nada en el proyecto. La orden de la interfaz que la lanza («Curvas y líneas
  de rotura del diseño…») es de la T23.
- :func:`recompute_breaklines`: el recálculo de «Recalcular lo obsoleto» (RF-008-26), por el mismo trabajo; devuelve la operación nueva
  aún «en curso». Lo registra ``bl/ops/des.py`` (``BREAKLINE_RECOMPUTE``); el tipo de trabajo, ``bl/ops/des_contours.register`` con los
  demás de ``design.jobs``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any

from ...core.errors import GeoblenderError
from ...core.i18n import format_number, tr
from ...core.provenance.operations import OperationHandle, begin_operation
from ...design import jobs, provenance
from ...gis import jobs as gis_jobs
from ...jobs.ingest import job_outcome
from ..scene import project_session
from . import core_provenance
from .core_provenance import error_text

if TYPE_CHECKING:  # importarlos al habilitar arrastra el recálculo (RNF-001-03): al usarlos
    from ...core.provenance.recompute import RecomputeRequest

LOGGER = logging.getLogger(__name__)
_SUCCEEDED = "succeeded"  # el final de un trabajo que terminó bien (jobs.records)

__all__ = ["recompute_breaklines", "start_breaklines"]


def start_breaklines(project: Any, surface: str, *, version: str, name: str | None = None, pits: Iterable[str] = (),
                     roads: Iterable[str] = (), frozen: str | None = None, edges: bool = False,
                     launch: Callable[..., Any] | None = None) -> tuple[OperationHandle, Any]:
    """Las roturas de la superficie de diseño ``surface`` (el nombre de su dato; congelada si se da ``frozen``) en la versión ``version``
    (uid o código), con el nombre ``name`` (por defecto, el de la superficie), de las cortas ``pits`` y las pistas ``roads`` (por código;
    ninguna: todas las calculadas y vivas), de su escalonado registrado y, con ``edges``, sus bordes con el terreno del que parte y los
    contornos de las plataformas (T19): empieza la operación y lanza su trabajo con ``launch`` (por
    defecto, ``core_provenance.launch_job``). Devuelve la operación «en curso» y el trabajo. Los rechazos de
    ``design.breaklines.breakline_request`` (RF-028-17 incluido) y de la procedencia, sin escribir nada; si no se puede lanzar, la
    operación queda fallida con su motivo y el error sigue."""
    from ...design import breaklines  # al usarlo (RNF-001-03)

    found, settings, inputs = breaklines.breakline_request(project, surface, version=version, name=name, pits=pits, roads=roads,
                                                           frozen=frozen, edges=edges)
    handle = begin_operation(project, provenance.BREAKLINES, settings=settings, inputs=inputs, params=breaklines.FILTER_PARAMS,
                             executor="job_thread", version=found.uid)
    return handle, _launch(handle, launch or core_provenance.launch_job)


def _consumed(handle: OperationHandle, role: str) -> Any:
    (found,) = [item for item in handle.inputs if item.role == role]
    return found


def _launch(handle: OperationHandle, launch: Callable[..., Any]) -> Any:
    """Lanza el trabajo ``des_breaklines`` de la operación «en curso» ``handle``: lee lo que usan sus fuentes y copia a ``in/`` la superficie
    y la rejilla de bermas que consume; si no se puede, la deja fallida con su motivo y el error sigue."""
    from ...core.versions import read as versions_read  # al usarlos (RNF-001-03)
    from ...design import breaklines
    from ...gis.profile_store import surface_file
    from ...gis.store import project_references

    project = handle.project
    name = str(handle.settings["name"])
    try:
        with project.read() as conn:
            version = versions_read.version(conn, handle.version_uid)
        if version is None:
            raise ValueError(f"la operación {handle.uid} no es de una versión")
        sources = breaklines.read_breakline_sources(project, version, handle.settings, filters=breaklines.filters_of(handle))
        params, arrays = jobs.breakline_job_payload(sources)
        files: dict[str, Any] = {}
        count = 0
        if sources.needs_surface:
            path, record = surface_file(project, _consumed(handle, provenance.SURFACE_ROLE))
            if record.kind != "raster":
                raise ValueError(f"«{record.name}» es un TIN: las líneas de rotura son de una rejilla")
            files[jobs.INPUT_SURFACE] = path
            count = path.stat().st_size // 4
        if sources.berms is not None:
            path, _record = surface_file(project, _consumed(handle, provenance.FAMILIES_BY_CODE[provenance.BERMS_GRID].role))
            files[jobs.INPUT_BERMS] = path
        if sources.terrain is not None:
            path, record = surface_file(project, _consumed(handle, breaklines.START_SURFACE_ROLE))
            if record.kind != "raster":
                raise ValueError(f"«{record.name}» es un TIN: los bordes se miden con una rejilla")
            files[jobs.INPUT_TERRAIN] = path
        crs, vertical = project_references(project)
        params.update({"name": str(handle.settings["surface"]), "crs": gis_jobs.crs_json(crs), "vertical": gis_jobs.vertical_json(vertical),
                       "count": count})
    except BaseException as error:
        try:
            handle.fail(error_text(error))
        except Exception:  # noqa: BLE001 - el error que sigue es el de prepararlo
            LOGGER.warning("La operación «%s» (%s) sigue «en curso»", handle.op_type, handle.uid, exc_info=True)
        raise
    return launch(handle, jobs.DESIGN_BREAKLINES, label=tr("Design break lines «{name}»", name=name), params=params, inputs=files,
                  arrays=arrays, on_finish=lambda result: _finished(handle, result), grace_s=jobs.CANCEL_GRACE_S)


def _finished(handle: OperationHandle, result: Any) -> None:
    """El final de ``des_breaklines``: las roturas de ``out/`` a ``des_dbk_<nombre>_<vNN>``, escritas por el hilo de Blender en la
    transacción que incorpora la operación (RF-028-24; principio 7). Si el trabajo no terminó bien, la procedencia la deja cancelada o
    fallida con el motivo de la 004 y no se escribe nada."""
    if result.state != _SUCCEEDED:
        return
    from ...design import breaklines  # al usarlo (RNF-001-03)

    name = str(handle.settings["name"])
    try:
        outcome = job_outcome(result, result.job_dir)
        found = jobs.read_breaklines_npz(outcome.file(jobs.OUT_BREAKLINES.role))
        write = breaklines.breaklines_writer(handle.project, handle, found)
        core_provenance.ingest_job_result(handle, result, write, message=breaklines.breaklines_message(name, found))
    except Exception as error:  # noqa: BLE001 - la operación queda fallida con el motivo
        reason = error_text(error)
        LOGGER.warning("La operación «%s» (%s) no se incorporó", handle.op_type, handle.uid, exc_info=error)
        try:
            handle.fail(reason)
        except (GeoblenderError, TypeError, ValueError):
            pass  # ya terminó (la dejó así la escritura) o el proyecto no se puede escribir
        core_provenance.release_job(result.job_uid)
        project_session.notify(tr("The design break lines «{name}» have not been computed: {reason}", name=name, reason=reason))
        return
    project_session.notify(tr("Design break lines «{name}»: {count} lines, {discarded} discarded", name=name,
                              count=format_number(len(found.lines), 0), discarded=format_number(sum(found.discarded.values()), 0)))


def recompute_breaklines(request: RecomputeRequest) -> OperationHandle:
    """El recálculo de ``des.breaklines`` (RF-008-26): las mismas roturas con lo vigente y los mismos ajustes, por su trabajo; devuelve la
    operación nueva, que sustituye a la antigua, aún «en curso»."""
    handle = request.begin(executor="job_thread")
    _launch(handle, core_provenance.launch_job)
    return handle
