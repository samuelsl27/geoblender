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

- ``des_breaklines`` (T18; RF-028-16): ``name``, ``crs``, ``vertical``, ``count`` (las celdas, para estimar) y lo que leyeron las
  fuentes de las roturas en el hilo de Blender (:func:`breakline_job_payload`: las cortas, sus rampas, las pistas, la cantera y los
  contornos de las plataformas, con sus vértices y rejillas como arrays de ``in/``); ``surface`` y, si la tiene, ``berms`` y, con los
  bordes (T19), ``terrain`` (las rejillas, ``.tif``) → ``breaklines.npz``
  (:func:`write_breaklines_npz`): las roturas de ``design.breaklines.breaklines_from``, que escribe el hilo de Blender con
  ``design.breaklines.breaklines_writer``.
- ``des_design_contours`` (T15; RF-028-15): ``name``, ``crs`` y ``vertical`` (los del proyecto, en JSON: ``gis.jobs.crs_json``),
  ``base_m``, ``interval_m``, ``index_every_m``, ``index_offset_m``, ``simplify_m``, ``min_length_m`` (los valores con que se calculan:
  ``design.design_contours.contour_values``) y ``count`` (las celdas, para estimar); ``surface`` (la rejilla, ``.tif``) →
  ``contours.npz`` (``gis.jobs.write_contours``): las curvas de ``design.design_contours.design_contours_steps``, con las maestras a su
  cota nominal.

Python puro y numpy (nivel 8).
"""

from __future__ import annotations

import math
import numbers
import shutil
import sys
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any

import numpy as np

from ..core.errors import GeoblenderError
from ..gis.jobs import CELL_S as GRID_CELL_S
from ..gis.jobs import CONTOUR_CELL_S, JobOutput, crs_of, plain, vertical_of, write_contours
from ..jobs.catalog import WorkerInfo
from ..jobs.messages import JobError
from ..jobs.worker_api import JobCancelled, JobFailed

__all__ = [
    "BREAKLINE_CELL_S",
    "CANCEL_GRACE_S",
    "CELL_S",
    "DESIGN_BREAKLINES",
    "DESIGN_CONTOURS",
    "INPUT_BERMS",
    "INPUT_SURFACE",
    "INPUT_TERRAIN",
    "OUT_BREAKLINES",
    "OUT_CONTOURS",
    "OWNER",
    "RULE_PARAMS",
    "WORKER_INFOS",
    "WORKER_INFOS_BY_NAME",
    "WORKER_NAMES",
    "breakline_job_payload",
    "breakline_sources_of",
    "read_breaklines_npz",
    "run_breaklines",
    "run_design_contours",
    "write_breaklines_npz",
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
DESIGN_BREAKLINES = "des_breaklines"
"""Las líneas de rotura de una superficie de diseño (spec 028, T18)."""
INPUT_BERMS = "berms"
"""La entrada de ``in/`` con la rejilla de cotas de berma (``des_brm_``) de la superficie, si la tiene."""
INPUT_TERRAIN = "terrain"
"""La entrada de ``in/`` con el terreno del que parte la superficie, si se piden sus bordes (T19)."""
OUT_BREAKLINES = JobOutput("breaklines.npz", "breaklines")
"""Las roturas en ``out/`` (:func:`write_breaklines_npz`) y su papel."""
BREAKLINE_CELL_S = 2 * GRID_CELL_S + CONTOUR_CELL_S
"""Leer una celda de la superficie y de la rejilla de bermas y trazar los bordes de sus bermas (las cifras de la 006)."""
BREAKLINES_READING_TEXT = "Leyendo lo que usan las líneas de rotura…"
BREAKLINES_WRITING_TEXT = "Escribiendo las líneas de rotura…"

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


# --- Las líneas de rotura (T18) -------------------------------------------------------------------


def _references(ctx: Any) -> tuple[str, Any, Any]:
    """El nombre, el CRS y la referencia vertical de la petición; ``request_invalid`` si no valen."""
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
    return name, references[0], references[1]


def _packed(lines: list[Any]) -> np.ndarray:
    """Las polilíneas ``(n, 3)`` (o los valores ``(n,)``) de ``lines`` seguidas en un solo array."""
    return np.ascontiguousarray(np.concatenate(lines), dtype=np.float64)


def breakline_job_payload(sources: Any) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """Lo que lleva la petición de ``des_breaklines`` (T18) de lo que leyeron las fuentes en el hilo de Blender
    (``design.breaklines.BreaklineSources``), sin nada del proyecto: los parámetros (en JSON: las fuentes, lo descartado, los umbrales de
    D-5 por la clave de su parámetro —``None``, sin filtrar; T20— y, de cada corta,
    rampa y pista y de la cantera, lo que no son vértices) y los arrays de ``in/`` (los vértices seguidos, los semianchos y las rejillas de
    la cantera; ``launch_job(arrays=…)``). La superficie y la rejilla de bermas no van aquí: se copian a ``in/`` (:data:`INPUT_SURFACE`,
    :data:`INPUT_BERMS`). :func:`breakline_sources_of` lo deshace bit a bit."""
    params: dict[str, Any] = {"sources": list(sources.sources), "discarded": dict(sources.discarded), "berms": sources.berms is not None,
                              "pits": [], "ramps": [], "roads": [], "quarry": None, "terrain": sources.terrain is not None,
                              "platforms": [len(ring) for ring in sources.platforms],
                              "filters": None if sources.filters is None else sources.filters.params()}
    arrays: dict[str, np.ndarray] = {}
    for row in sources.pit_rows:
        params["pits"].append({"code": row.code, "name": row.name, "state": str(row.state), "bench": row.bench, "kind": row.kind,
                               "ramp": row.ramp, "closed": row.closed, "z_m": row.z_m, "n": len(row.points)})
    if sources.pit_rows:
        arrays["pit_points"] = _packed([row.points for row in sources.pit_rows])
    for side in sources.ramp_sides:
        params["ramps"].append({"code": side.code, "ramp": side.ramp, "bench": side.bench, "n": len(side.left_m)})
    if sources.ramp_sides:
        arrays["ramp_left"] = _packed([side.left_m for side in sources.ramp_sides])
        arrays["ramp_right"] = _packed([side.right_m for side in sources.ramp_sides])
    for road in sources.roads:
        params["roads"].append({"code": road.code, "name": road.name, "state": str(road.state), "width_m": road.width_m,
                                "n": len(road.points)})
    if sources.roads:
        arrays["road_points"] = _packed([road.points for road in sources.roads])
    if sources.platforms:
        arrays["platform_rings"] = _packed(list(sources.platforms))
    terms = sources.quarry
    if terms is not None:
        grid = terms.grid
        params["quarry"] = {"grid": [grid.west, grid.north, grid.dx, grid.dy, grid.ncols, grid.nrows], "heights": list(terms.heights),
                            "anchors": list(terms.anchors), "mode": terms.mode, "floors_layer": terms.floors_layer,
                            "min_thickness_m": terms.min_thickness_m, "anchor_grid": terms.anchor_grid is not None,
                            "floors": terms.floors is not None}
        arrays["quarry_start"] = np.ascontiguousarray(terms.start, dtype=np.float64)
        arrays["quarry_labels"] = np.ascontiguousarray(terms.labels, dtype=np.int64)
        if terms.anchor_grid is not None:
            arrays["quarry_anchor_grid"] = np.ascontiguousarray(terms.anchor_grid, dtype=np.float64)
        if terms.floors is not None:
            arrays["quarry_floors"] = np.ascontiguousarray(terms.floors, dtype=np.float64)
    return params, arrays


def _array(ctx: Any, name: str) -> np.ndarray:
    return np.load(ctx.input_path(name), allow_pickle=False)


def _split(values: np.ndarray, counts: list[int], what: str) -> list[np.ndarray]:
    if sum(counts) != len(values):
        raise ValueError(f"{what}: {len(values)} valores para {sum(counts)}")
    return np.split(values, np.cumsum(counts)[:-1]) if counts else []


def breakline_sources_of(ctx: Any) -> Any:
    """Lo que leyeron las fuentes (``design.breaklines.BreaklineSources``), de la petición y de ``in/`` (:func:`breakline_job_payload`);
    ``request_invalid`` si algo no vale."""
    from ..gis.grid import Grid
    from .breaklines import BreaklineFilters, BreaklineSources, QuarryTerms, RampSides
    from .pit_layer import PitLayerRow
    from .road_layer import RoadLayerRow

    params: Mapping[str, Any] = ctx.request.params
    try:
        pits = list(params.get("pits") or [])
        points = _split(_array(ctx, "pit_points"), [int(item["n"]) for item in pits], "los vértices de las cortas") if pits else []
        rows = tuple(PitLayerRow(item["code"], item["name"], item["state"], item["bench"], item["kind"], found, ramp=item["ramp"],
                                 z_m=item["z_m"], closed=bool(item["closed"])) for item, found in zip(pits, points, strict=True))
        ramps = list(params.get("ramps") or [])
        counts = [int(item["n"]) for item in ramps]
        lefts = _split(_array(ctx, "ramp_left"), counts, "los semianchos") if ramps else []
        rights = _split(_array(ctx, "ramp_right"), counts, "los semianchos") if ramps else []
        sides = tuple(RampSides(item["code"], item["ramp"], int(item["bench"]), left, right)
                      for item, left, right in zip(ramps, lefts, rights, strict=True))
        listed = list(params.get("roads") or [])
        axes = _split(_array(ctx, "road_points"), [int(item["n"]) for item in listed], "los ejes de las pistas") if listed else []
        roads = tuple(RoadLayerRow(code=item["code"], name=item["name"], class_name="", state=item["state"], profile="", points=found,
                                   width_m=item["width_m"]) for item, found in zip(listed, axes, strict=True))
        quarry = params.get("quarry")
        terms = None
        if quarry is not None:
            west, north, dx, dy, ncols, nrows = quarry["grid"]
            terms = QuarryTerms(Grid(float(west), float(north), float(dx), float(dy), int(ncols), int(nrows)), _array(ctx, "quarry_start"),
                                _array(ctx, "quarry_labels").astype(np.intp), tuple(float(v) for v in quarry["heights"]),
                                tuple(float(v) for v in quarry["anchors"]), str(quarry["mode"]),
                                _array(ctx, "quarry_anchor_grid") if quarry["anchor_grid"] else None,
                                _array(ctx, "quarry_floors") if quarry["floors"] else None, str(quarry["floors_layer"]),
                                float(quarry["min_thickness_m"]))
        counts = [int(item) for item in params.get("platforms") or []]
        rings = tuple(_split(_array(ctx, "platform_rings"), counts, "los contornos de las plataformas")) if counts else ()
        discarded = {str(key): int(value) for key, value in dict(params.get("discarded") or {}).items()}
        wanted = params.get("filters")
        filters = None if wanted is None else BreaklineFilters.from_params(dict(wanted))
        return BreaklineSources(tuple(str(item) for item in params["sources"]), rows, sides, roads,
                                INPUT_BERMS if params.get("berms") else None, terms, MappingProxyType(discarded),
                                INPUT_TERRAIN if params.get("terrain") else None, rings, filters)
    except JobError:
        raise
    except (KeyError, TypeError, ValueError, OSError) as error:
        raise _request_invalid(ctx, f"lo que leen las fuentes de las roturas no vale: {error}") from None


def write_breaklines_npz(path: Any, found: Any) -> None:
    """Las roturas ``found`` (``design.breaklines.Breaklines``) en el ``.npz`` ``path`` de ``out/``: sus vértices seguidos, cuántos tiene
    cada una, su tipo, su cota, su altura, su banco, su longitud y su pendiente (``NaN`` o sin banco: vacío) y lo descartado por motivo.
    :func:`read_breaklines_npz` lo deshace bit a bit."""
    from .breaklines import KINDS

    lines = found.lines

    def column(name: str) -> np.ndarray:
        return np.array([np.nan if getattr(line, name) is None else getattr(line, name) for line in lines], dtype=np.float64)

    arrays = {
        "xyz": np.concatenate([line.xyz for line in lines]) if lines else np.zeros((0, 3)),
        "counts": np.array([len(line.xyz) for line in lines], dtype=np.int64),
        "kinds": np.array([KINDS.index(line.kind) for line in lines], dtype=np.int64),
        "levels": column("level_m"), "heights": column("bench_height_m"), "lengths": column("length_m"),
        "gradients": column("gradient_pct"),
        "benches": np.array([0 if line.bench is None else line.bench for line in lines], dtype=np.int64),
        "has_bench": np.array([line.bench is not None for line in lines], dtype=bool),
        "reasons": np.array(list(found.discarded), dtype=str), "discards": np.array(list(found.discarded.values()), dtype=np.int64),
    }
    with open(path, "wb") as stream:
        np.savez(stream, **arrays)


def read_breaklines_npz(path: Any) -> Any:
    """Las roturas (``design.breaklines.Breaklines``) del ``.npz`` de :func:`write_breaklines_npz`, bit a bit."""
    from .breaklines import KINDS, Breakline, Breaklines

    def value(array: np.ndarray, k: int) -> float | None:
        number = float(array[k])
        return None if math.isnan(number) else number

    with np.load(path, allow_pickle=False) as data:
        counts = data["counts"]
        parts = np.split(data["xyz"], np.cumsum(counts)[:-1]) if len(counts) else []
        lines = tuple(Breakline(np.array(xyz), KINDS[int(data["kinds"][k])], value(data["levels"], k), value(data["heights"], k),
                                int(data["benches"][k]) if bool(data["has_bench"][k]) else None, value(data["lengths"], k),
                                value(data["gradients"], k)) for k, xyz in enumerate(parts))
        discarded = {str(reason): int(count) for reason, count in zip(data["reasons"], data["discards"], strict=True)}
    return Breaklines(lines, MappingProxyType(discarded))


def run_breaklines(ctx: Any) -> dict[str, Any]:
    """``des_breaklines`` (T18): las líneas de rotura de lo que leyeron sus fuentes (:func:`breakline_sources_of`), con la superficie de
    ``in/surface``, la rejilla de bermas de ``in/berms`` y el terreno de ``in/terrain`` si las necesitan
    (``design.breaklines.breaklines_from``: la corta, las bermas —también las de una cantera, al vuelo—, las pistas y los bordes), en ``breaklines.npz``, con su avance y su cancelación (RF-028-24); el resumen dice
    cuántas y lo descartado. Si se cancela o falla, ``out/`` vacía."""
    try:
        return _run_breaklines(ctx)
    except BaseException as error:
        _clear_outputs(ctx)
        if isinstance(error, GeoblenderError) and not isinstance(error, JobError):
            values = getattr(error, "values", None)
            raise JobFailed(error.code, msgid=getattr(error, "msgid", None) or str(error), text=str(error),
                            values={str(key): plain(value) for key, value in dict(values if isinstance(values, Mapping)
                                                                               else error.context).items()}) from None
        raise


def _grid_input(ctx: Any, name: str, crs: Any, vertical: Any, progress: Callable[..., None]) -> Any:
    from ..gis.geotiff.reader import read_geotiff
    from ..gis.raster import Raster

    path = ctx.input_path(name)
    if path.suffix.lower() not in (".tif", ".tiff"):
        raise _request_invalid(ctx, f"«{path.name}» no es una rejilla (.tif): las roturas son de una rejilla")
    source = read_geotiff(path, max_cells=sys.maxsize, progress=progress, cancelled=_cancelled(ctx))
    if source.declared_crs is not None and source.declared_crs.epsg != crs.epsg:
        raise _request_invalid(ctx, f"la rejilla «{path.name}» está en EPSG:{source.declared_crs.epsg}, no en el del proyecto "
                                    f"(EPSG:{crs.epsg})")
    return Raster(source.grid, source.values, crs, vertical)


def _run_breaklines(ctx: Any) -> dict[str, Any]:
    from .breaklines import breaklines_from

    _name, crs, vertical = _references(ctx)
    sources = breakline_sources_of(ctx)
    ctx.progress(0.0, BREAKLINES_READING_TEXT)
    surface = _grid_input(ctx, INPUT_SURFACE, crs, vertical, _span(ctx, 0.0, 0.1)) if sources.needs_surface else None
    berms = _grid_input(ctx, INPUT_BERMS, crs, vertical, _span(ctx, 0.1, 0.15)) if sources.berms is not None else None
    terrain = _grid_input(ctx, INPUT_TERRAIN, crs, vertical, _span(ctx, 0.15, 0.2)) if sources.terrain is not None else None
    found = breaklines_from(sources, surface, berms, terrain, progress=_span(ctx, 0.2, 0.9))
    ctx.progress(0.9, BREAKLINES_WRITING_TEXT)
    write_breaklines_npz(ctx.output_path(OUT_BREAKLINES.file), found)
    summary = {"lines": len(found.lines), "vertices": sum(len(line.xyz) for line in found.lines), "discarded": dict(found.discarded),
               "outputs": {OUT_BREAKLINES.role: {"file": OUT_BREAKLINES.relative}}}
    ctx.progress(1.0, DONE_TEXT)  # el último punto de cancelación, con todo escrito
    ctx.add_output(ctx.output_path(OUT_BREAKLINES.file), OUT_BREAKLINES.role)
    return summary


def _count_estimate(rate_s: float) -> Callable[[Mapping[str, Any]], float | None]:
    """La estimación ``count`` (celdas) × ``rate_s``; ``None`` sin ``count``."""

    def estimate(params: Mapping[str, Any]) -> float | None:
        count = params.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            return None
        return count * rate_s

    return estimate


_LABELS: Mapping[str, str] = MappingProxyType({DESIGN_CONTOURS: "Compute the contour lines of a design",
                                               DESIGN_BREAKLINES: "Compute the break lines of a design"})
"""El nombre visible (``msgid``) de cada tipo; su español, en ``core/i18n/messages.toml``."""

WORKER_INFOS: tuple[WorkerInfo, ...] = (
    WorkerInfo(DESIGN_CONTOURS, _LABELS[DESIGN_CONTOURS], estimate_s=_count_estimate(CELL_S), run=run_design_contours),
    WorkerInfo(DESIGN_BREAKLINES, _LABELS[DESIGN_BREAKLINES], estimate_s=_count_estimate(BREAKLINE_CELL_S), run=run_breaklines),
)
"""Los tipos de trabajo del diseño, para ``jobs.catalog.register_worker`` desde ``bl/ops/des_contours.py``: entorno ``blender`` y
automáticos, con la estimación por ``count`` (celdas)."""

WORKER_INFOS_BY_NAME: Mapping[str, WorkerInfo] = MappingProxyType({info.name: info for info in WORKER_INFOS})
"""Los tipos de trabajo del diseño por nombre (solo lectura)."""
WORKER_NAMES: tuple[str, ...] = tuple(info.name for info in WORKER_INFOS)
"""Los nombres de los tipos de trabajo del diseño, en su orden."""
