# SPDX-License-Identifier: GPL-3.0-or-later
"""Los trabajos del diseño (spec 028, T15; HU-028-3; RF-028-15, RF-028-24; plan 028 §5.3 «Trabajos»; ADR-0010; principio 7).

Lo que puede pasar de 1 s va a los trabajos de la 004 (progreso en la barra de estado y cancelación). Este módulo declara sus tipos
(:data:`WORKER_INFOS`, cada uno con su estimador de duración y su función ``run``) y ``bl/ops/des_contours.py`` los registra con
``jobs.catalog.register_worker``: ``jobs/`` no importa ``design`` (ARQ-07). Cada ``workers/des_<tipo>.py`` envuelve la misma función, así
que el hilo de Blender y el proceso aparte hacen lo mismo. En el entorno ``blender`` (sin motor de cálculo) y automáticos: en el hilo si
se estiman en ≤ 5 s (RF-004-03); si no, en proceso aparte.

**El worker no abre el proyecto ni escribe en él** (principio 7; ARQ-11): la superficie la copia ``bl`` a ``in/`` antes de lanzarlo (la
petición lleva su ruta relativa, nunca una del proyecto) y los parámetros van resueltos; el resultado queda en ``out/`` con su huella
(``WorkerContext.add_output``) y lo escribe en el proyecto el hilo de Blender al incorporarlo (``design.design_contours.contours_writer``
con ``ingest_job``). Cancelar a mitad, o un fallo, deja ``out/`` vacía; un error del dominio para el usuario es ``JobFailed`` con su código
y su texto (RF-004-12), y una petición que no vale, ``request_invalid``.

- ``des_design_contours`` (T15; RF-028-15): ``name``, ``crs`` y ``vertical`` (los del proyecto, en JSON: ``gis.jobs.crs_json``),
  ``base_m``, ``interval_m``, ``index_every_m``, ``index_offset_m``, ``simplify_m``, ``min_length_m`` (los valores con que se calculan:
  ``design.design_contours.contour_values``) y ``count`` (las celdas, para estimar); ``surface`` (la rejilla, ``.tif``) →
  ``contours.npz`` (``gis.jobs.write_contours``): las curvas de ``design.design_contours.design_contours_steps``, con las maestras a su
  cota nominal.

Python puro y numpy (nivel 8).
"""

from __future__ import annotations

import numbers
import shutil
import sys
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any

from ..core.errors import GeoblenderError
from ..gis.jobs import CELL_S as GRID_CELL_S
from ..gis.jobs import CONTOUR_CELL_S, JobOutput, crs_of, plain, vertical_of, write_contours
from ..jobs.catalog import WorkerInfo
from ..jobs.messages import JobError
from ..jobs.worker_api import JobCancelled, JobFailed

__all__ = [
    "CANCEL_GRACE_S",
    "CELL_S",
    "DESIGN_CONTOURS",
    "INPUT_SURFACE",
    "OUT_CONTOURS",
    "OWNER",
    "RULE_PARAMS",
    "WORKER_INFOS",
    "WORKER_INFOS_BY_NAME",
    "WORKER_NAMES",
    "run_design_contours",
]

OWNER = "des"
"""El módulo dueño de sus trabajos (``JobRequest.owner``)."""
CANCEL_GRACE_S = 1.0
"""Plazo de gracia de sus peticiones (el mínimo de la 004): cancelar para en ≤ 2 s."""
DESIGN_CONTOURS = "des_design_contours"
"""Las curvas de nivel de una superficie de diseño (spec 028, T15)."""
INPUT_SURFACE = "surface"
"""La entrada de ``in/`` con la superficie (la rejilla del proyecto o de la versión, viva o congelada)."""
OUT_CONTOURS = JobOutput("contours.npz", "contours")
"""Las curvas en ``out/`` (``gis.jobs.write_contours``) y su papel."""
RULE_PARAMS: tuple[str, ...] = ("base_m", "interval_m", "index_every_m", "index_offset_m", "simplify_m", "min_length_m")
"""Los valores con que se calculan las curvas, por su nombre en la petición (los de ``design.design_contours.contour_values``)."""
CELL_S = GRID_CELL_S + CONTOUR_CELL_S
"""Leer una celda de la superficie y trazar sus curvas (las cifras de la 006, ``gis.jobs``)."""

READING_TEXT = "Leyendo la superficie de diseño…"
WRITING_TEXT = "Escribiendo las curvas…"
DONE_TEXT = "Terminado"


def _request_invalid(ctx: Any, detail: str) -> JobError:
    request = ctx.request
    job = next((name for name in (request.label, request.worker) if isinstance(name, str) and name.strip()), OWNER)
    return JobError("request_invalid", job=job, detail=detail)


def _span(ctx: Any, low: float, high: float) -> Callable[..., None]:
    def progress(fraction: float, text: str = "") -> None:
        ctx.progress(low + (high - low) * min(max(float(fraction), 0.0), 1.0), text)

    return progress


def _cancelled(ctx: Any) -> Callable[[], bool]:
    def probe() -> bool:
        try:
            ctx.check_cancelled()
        except JobCancelled:
            return True
        return False

    return probe


def _clear_outputs(ctx: Any) -> None:
    """Deja ``out/`` vacía (cancelación o fallo: ningún resultado, RF-028-24)."""
    folder = ctx.job_dir.outputs_dir
    if not folder.is_dir():
        return
    for child in folder.iterdir():
        if child.is_dir():
            shutil.rmtree(child, ignore_errors=True)
        else:
            child.unlink(missing_ok=True)


def _values(ctx: Any) -> tuple[str, Any, Any, dict[str, float]]:
    params: Mapping[str, Any] = ctx.request.params
    name = params.get("name", "")
    if not isinstance(name, str):
        raise _request_invalid(ctx, f"«name» no es un texto ({name!r})")
    references = []
    for key, parse in (("crs", crs_of), ("vertical", vertical_of)):
        if params.get(key) is None:
            raise _request_invalid(ctx, f"falta «{key}»")
        try:
            references.append(parse(params[key]))
        except (TypeError, ValueError) as error:
            raise _request_invalid(ctx, f"«{key}» no vale: {error}") from None
    values: dict[str, float] = {}
    for key in RULE_PARAMS:
        value = params.get(key)
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            raise _request_invalid(ctx, f"«{key}» no es un número ({value!r})")
        values[key] = float(value)
    return name, references[0], references[1], values


def run_design_contours(ctx: Any) -> dict[str, Any]:
    """``des_design_contours``: las curvas de nivel de la superficie de diseño de ``in/surface`` (RF-028-15) en ``contours.npz``, con
    su avance y su cancelación (RF-028-24); el resumen dice cuántas curvas, maestras y vértices. Si se cancela o falla, ``out/`` vacía."""
    try:
        return _run_design_contours(ctx)
    except BaseException as error:
        _clear_outputs(ctx)
        if isinstance(error, GeoblenderError) and not isinstance(error, JobError):
            values = getattr(error, "values", None)
            raise JobFailed(error.code, msgid=getattr(error, "msgid", None) or str(error), text=str(error),
                            values={str(key): plain(value) for key, value in dict(values if isinstance(values, Mapping)
                                                                               else error.context).items()}) from None
        raise


def _run_design_contours(ctx: Any) -> dict[str, Any]:
    from ..gis.geotiff.reader import read_geotiff
    from ..gis.raster import Raster
    from .design_contours import design_contours

    name, crs, vertical, values = _values(ctx)
    path = ctx.input_path(INPUT_SURFACE)
    if path.suffix.lower() not in (".tif", ".tiff"):
        raise _request_invalid(ctx, f"la superficie «{path.name}» no es una rejilla (.tif): las curvas de diseño son de una rejilla")
    ctx.progress(0.0, READING_TEXT)
    source = read_geotiff(path, max_cells=sys.maxsize, progress=_span(ctx, 0.0, 0.15), cancelled=_cancelled(ctx))
    if source.declared_crs is not None and source.declared_crs.epsg != crs.epsg:
        raise _request_invalid(ctx, f"la rejilla «{path.name}» está en EPSG:{source.declared_crs.epsg}, no en el del proyecto "
                                    f"(EPSG:{crs.epsg})")
    raster = Raster(source.grid, source.values, crs, vertical)
    lines = design_contours(raster, name=name, progress=_span(ctx, 0.15, 0.9), cancelled=_cancelled(ctx), **values)
    ctx.progress(0.9, WRITING_TEXT)
    write_contours(ctx.output_path(OUT_CONTOURS.file), lines)
    summary = {"contours": len(lines), "index": sum(1 for line in lines if line.is_index),
               "vertices": sum(len(line.xyz) for line in lines),
               "outputs": {OUT_CONTOURS.role: {"file": OUT_CONTOURS.relative}}}
    ctx.progress(1.0, DONE_TEXT)  # el último punto de cancelación, con todo escrito
    ctx.add_output(ctx.output_path(OUT_CONTOURS.file), OUT_CONTOURS.role)
    return summary


def _count_estimate(rate_s: float) -> Callable[[Mapping[str, Any]], float | None]:
    """La estimación ``count`` (celdas) × ``rate_s``; ``None`` sin ``count``."""

    def estimate(params: Mapping[str, Any]) -> float | None:
        count = params.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            return None
        return count * rate_s

    return estimate


_LABELS: Mapping[str, str] = MappingProxyType({DESIGN_CONTOURS: "Compute the contour lines of a design"})
"""El nombre visible (``msgid``) de cada tipo; su español, en ``core/i18n/messages.toml``."""

WORKER_INFOS: tuple[WorkerInfo, ...] = (
    WorkerInfo(DESIGN_CONTOURS, _LABELS[DESIGN_CONTOURS], estimate_s=_count_estimate(CELL_S), run=run_design_contours),
)
"""Los tipos de trabajo del diseño, para ``jobs.catalog.register_worker`` desde ``bl/ops/des_contours.py``: entorno ``blender`` y
automáticos, con la estimación por ``count`` (celdas)."""

WORKER_INFOS_BY_NAME: Mapping[str, WorkerInfo] = MappingProxyType({info.name: info for info in WORKER_INFOS})
"""Los tipos de trabajo del diseño por nombre (solo lectura)."""
WORKER_NAMES: tuple[str, ...] = tuple(info.name for info in WORKER_INFOS)
"""Los nombres de los tipos de trabajo del diseño, en su orden."""
