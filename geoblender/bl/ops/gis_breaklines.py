# SPDX-License-Identifier: GPL-3.0-or-later
"""«Curvas y líneas de rotura del diseño…» (spec 028, T23; HU-028-3; RF-028-20, RF-028-23, RF-028-24; plan 028 §5.3 y §5.5; D-6; UI-01,
UI-02, UI-04, UI-13, UI-21, UI-24, UI-28).

:class:`GEOBLENDER_OT_gis_export_breaklines` (``geoblender.gis_export_breaklines``, Proyecto ▸ Intercambio ▸ Exportar ▸ Terreno y SIG; R-61;
desde la T46, también ↗ en Diseño ▸ Exportar y en Topografía ▸ Exportar, junto a «Capas a GeoPackage…»: la misma orden, del catálogo)
exporta a GeoPackage las curvas y las líneas de rotura de una superficie de diseño de la versión activa, **una capa por tipo** con el nombre
y el color del catálogo de capas (``design.breakline_export``, ``gis.layer_catalog``):

- **El diálogo**: la superficie (una lista con el nombre para una persona de cada superficie de la versión activa, UI-04; las de
  ``bl.ops.gis_profile.offered_surfaces``), qué tipos exportar (curvas, maestras, cabeza, pie, rampas y plataformas marcados; los bordes de
  excavación y de relleno, opcionales y sin marcar, UI-21; sin escalonado registrado, la cabeza, el pie y las rampas en gris con su porqué,
  RF-028-17), el formato (el DXF en gris con «Disponible con la spec 023» hasta la T27, UI-13), el fichero (``exports/`` del proyecto o, en
  solo lectura, la carpeta personal) y «Sustituir»; plegado en «Avanzado» (UI-02), las capas del catálogo de lo marcado (nombre y color
  ACI, UI-03) y «Recalcular aunque esté al día». **Antes de exportar dice lo que cuesta** (UI-24): las capas que saldrán y, si hay que
  calcular algo, qué y por qué (no están, están obsoletas o les faltan los bordes) y cuánto tardará, en segundo plano y cancelable. **No
  promete capas vacías** (T46, hallazgo 7 del H3): de lo guardado al día cuenta solo las capas con líneas y nombra las que no se escribirán;
  si hay que calcular, «hasta N capas; las vacías no se escriben»; el mensaje final, un aviso si alguna salió vacía, las nombra antes que la
  lista de lo escrito. **El fichero sigue a la superficie elegida** (T46, como la T45), salvo uno escrito a mano.
- **Lo que falta se calcula** (RF-028-24): las curvas (``bl.ops.des_contours.start_design_contours``) y las roturas
  (``bl.ops.des_breaklines.start_breaklines``, con los bordes si se piden ellos o las plataformas) con sus trabajos, y **al terminar
  todos bien** el hilo de Blender exporta y lo dice (``project_session.notify``); si uno se cancela o falla, no se exporta nada y se dice por
  qué. Lo que está al día se exporta en el acto.
- **Exportar no escribe en el proyecto** (D-29 de la 011): vale en solo lectura y con la versión superada mientras no haya que calcular; la
  guarda de destinos de la 008 y, sobre un fichero que existe, la confirmación para sustituir (como «Exportar perfiles…»).
- **En gris con su causa** (UI-13, RF-028-23): sin proyecto abierto o sin versión activa.
- **El MDT de un avance** (T37; D-16, RF-028-16, RF-028-17): está en la lista y su cabeza, su pie y sus rampas son **las de**
  ``reserves.advance_breaklines`` (las del escalonado de la superficie de la que sale cada frente, recortadas con el área avanzada a media celda
  y filtradas), calculadas al exportar en el hilo de Blender, no las de ``des.breaklines`` del MDT (que suma las cortas de la versión sin
  recortar); las curvas, los bordes y las plataformas salen como de cualquier superficie. Sin herencia trazable, la cabeza, el pie y las
  rampas en gris con el rechazo de RF-028-17 (``advance_refusal``, sin calcular nada). **Procedencia**: exportar no es una operación (D-29 de
  la 011) y estas roturas no se guardan (decisión de la T24), así que nada se escribe en el proyecto ni hay entradas que anotar (la D-14 de la
  009 no entra: no hay operación); lo exportado lo dice el GeoPackage (la descripción de cada capa de roturas nombra la superficie de la que
  salen, la capa del área avanzada y el periodo; el campo ``surface``, el MDT) y el aviso, con lo descartado al recortar.

El cálculo y el dominio se importan al usarlos: habilitar no los carga.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from ...core.errors import GeoblenderError
from ...core.i18n import format_number, tr
from ..scene import project_session
from ..scene import versions as scene_versions
from .core_provenance import error_text, read_only_dirs
from .gis import open_reason
from .gis_profile import DIALOG_WIDTH, NONE, _first_window, _invoke_later, _nothing, _wrapped, draw_footer

LOGGER = logging.getLogger("geoblender.bl.ops")
TRANSLATION_CONTEXT = "Geoblender"
EXPORT_BREAKLINES = "geoblender.gis_export_breaklines"
_FIELD = {"SKIP_SAVE"}
_HIDDEN = {"HIDDEN", "SKIP_SAVE"}
_SUCCEEDED = "succeeded"
FORMAT_ITEMS = (("GPKG", "GeoPackage", "One layer per type with Z, the CRS of the project, its fields and its QGIS style"),
                ("DXF", "DXF", "One layer per type with its ACI colour, as 3D polylines, for CAD (available with spec 023)"))
"""Los formatos: el GeoPackage (T23) y el DXF, en gris hasta la spec 023 (T27; UI-13)."""
WRITABLE_FORMATS = frozenset({"GPKG"})
NOT_SURFACES = frozenset({"berms", "excavation_area", "classification", "stockpile_thickness", "body_thickness", "road_access"})
"""Los papeles de las rejillas de una versión que no son una superficie de cotas (bermas, códigos y espesores): no se ofrecen."""


def kind_text(kind: str) -> str:
    """El nombre para una persona de cada tipo (``design.breakline_export.EXPORT_KINDS``)."""
    return {"contours": tr("Contour lines"), "index_contours": tr("Index contour lines"), "crest": tr("Bench crests"),
            "toe": tr("Bench toes"), "ramp": tr("Ramp edges"), "edge_cut": tr("Excavation edges"), "edge_fill": tr("Fill edges"),
            "platform": tr("Platform outlines")}[kind]




@dataclass(eq=False)
class _Choices:
    """Lo leído del proyecto para el diálogo (listas vivas del módulo: Blender no copia lo que devuelve un ``items``)."""

    surfaces: list[tuple[str, str, str]] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)
    states: dict[tuple[str, bool], Any] = field(default_factory=dict)
    advances: dict[str, Any] = field(default_factory=dict)
    counts: dict[tuple[str, bool, bool], dict[str, int | None]] = field(default_factory=dict)


_CHOICES = _Choices()


@dataclass(eq=False)
class _Pending:
    """Una exportación que espera a sus cálculos: el proyecto, lo pedido y las operaciones que faltan por terminar."""

    project_uid: str
    version_uid: str
    surface: str
    label: str
    kinds: tuple[str, ...]
    target: Path
    overwrite: bool
    waiting: set[str] = field(default_factory=set)
    failed: str = ""
    advance: bool = False


_PENDING: list[_Pending] = []


def current_project() -> Any:
    return project_session.current()


def _no_surface_text() -> str:
    return tr("There are no design surfaces in the active version: create one in Design")


def refresh_surfaces(project: Any, version_uid: str) -> None:
    """Vuelve a leer las superficies de la versión activa (``bl.ops.gis_profile.offered_surfaces``: sin la máscara, con el nombre para una
    persona; sin lo congelado ni los estados de una escombrera; los MDT de los avances, sí: T37) para la lista del diálogo (UI-04)."""
    from ...reserves.surfaces import ORIGIN_ADVANCE, ORIGIN_SURFACE
    from .gis_profile import offered_surfaces, surface_detail

    _CHOICES.surfaces, _CHOICES.labels, _CHOICES.states, _CHOICES.advances, _CHOICES.counts = [], {}, {}, {}, {}
    if project is None or not version_uid:
        return
    offered = [surface for surface in offered_surfaces(project, version_uid)
               if surface.version_uid == version_uid and str(surface.status) != "frozen" and surface.origin in (ORIGIN_SURFACE, ORIGIN_ADVANCE)]
    with project.read() as conn:
        roles = {}
        for surface in offered:
            row = conn.execute("SELECT role FROM gb_operation_io WHERE item_uid = ? AND direction = 'out' AND item_kind = 'dataset' "
                               "ORDER BY fid DESC LIMIT 1", (surface.uid,)).fetchone()
            roles[surface.name] = "" if row is None else str(row[0])
    for surface in offered:
        if roles.get(surface.name) in NOT_SURFACES:
            continue
        _CHOICES.surfaces.append((surface.name, surface.shown, surface_detail(surface)))
        _CHOICES.labels[surface.name] = surface.shown


def surface_items(_self: Any, _context: Any) -> list[tuple[str, str, str]]:
    """Las superficies de la versión activa, por su nombre para una persona."""
    return _CHOICES.surfaces or _nothing(_no_surface_text())


def export_target(project: Any, surface: str) -> Path:
    """El fichero que propone el diálogo para la superficie ``surface`` (el nombre de su dato): ``exports/<superficie>_<v01>_curvas_y_roturas.gpkg``
    del proyecto o, en solo lectura, ese nombre en la carpeta personal (T23)."""
    from ...gis import provenance as gis_provenance

    shown = scene_versions.active()
    code = f"_{str(shown.code).lower()}" if shown is not None else ""
    folder = Path(project.root, gis_provenance.EXPORTS_FOLDER) if project.writable else Path.home()
    return folder / f"{gis_provenance.dataset_slug(surface)}{code}_curvas_y_roturas.gpkg"


def follow_surface(self: Any, _context: Any) -> None:
    """El ``update`` de la lista de superficies (T46, el patrón de la T45 en «Exportar perfiles…»; UI-03, UI-21): al elegir otra, el fichero
    propuesto pasa al de ella (:func:`export_target`), salvo que la persona lo haya escrito a mano o elegido con el explorador (el fichero ya
    no es el último propuesto, ``proposed``): ese no se toca. Vacío, se vuelve a proponer. Con ``surface_name`` (desde un guion), la lista no
    manda. Solo cambia el diálogo."""
    shown = str(getattr(self, "filepath", "") or "")
    if (shown and shown != str(getattr(self, "proposed", "") or "")) or str(getattr(self, "surface_name", "") or "").strip():
        return
    surface = str(getattr(self, "surface", "") or "")
    project = current_project()
    if project is None or surface not in _CHOICES.labels:
        return
    self.filepath = self.proposed = str(export_target(project, surface))


@dataclass(frozen=True)
class AdvanceSource:
    """El MDT de un avance (T37): su versión, de dónde salen sus roturas (``reserves.advance_breaklines.AdvanceTrace``) y, sin herencia
    trazable, el rechazo de RF-028-17 (vacío si no lo hay)."""

    version: Any
    trace: Any
    refusal: str = ""


def advance_of(project: Any, version_uid: str, surface: str) -> AdvanceSource | None:
    """Si ``surface`` es el MDT vivo de un avance de la versión ``version_uid``, de dónde salen sus roturas (:class:`AdvanceSource`, sin
    calcularlas); si no, ``None``. Una vez por diálogo."""
    if surface not in _CHOICES.advances:
        from ...core.versions import read as versions_read
        from ...reserves import advance_breaklines
        from ...reserves import provenance as res_provenance

        found = None
        if surface.startswith(res_provenance.FAMILIES_BY_CODE[res_provenance.ADVANCE_SURFACE].prefix):
            with project.read() as conn:
                version = versions_read.version(conn, version_uid)
            try:
                trace = advance_breaklines.advance_trace(project, version, surface) if version is not None else None
            except ValueError:
                trace = None
            if trace is not None:
                refusal = advance_breaklines.advance_refusal(project, version, surface)
                found = AdvanceSource(version, trace, "" if refusal is None else error_text(refusal))
        _CHOICES.advances[surface] = found
    return _CHOICES.advances[surface]


def state_of(project: Any, version_uid: str, surface: str, edges: bool) -> Any:
    """Lo guardado de ``surface`` (``design.breakline_export.export_state``), una vez por diálogo; del MDT de un avance (T37), con la cabeza,
    el pie y las rampas aparte (``bench_apart``) y su rechazo, el de :func:`advance_of`."""
    key = (surface, edges)
    if key not in _CHOICES.states:
        from dataclasses import replace

        from ...design import breakline_export  # al usarlo: habilitar no lo carga

        state = breakline_export.export_state(project, version_uid, surface, edges=edges)
        advance = advance_of(project, version_uid, surface)
        if advance is not None:
            state = replace(state, bench_refusal=advance.refusal, bench_apart=True)
        _CHOICES.states[key] = state
    return _CHOICES.states[key]


def _seconds(worker: str, cells: int) -> float | None:
    from ...design import jobs as design_jobs

    estimate = design_jobs.WORKER_INFOS_BY_NAME[worker].estimate_s
    return None if estimate is None or cells <= 0 else estimate({"count": int(cells)})


def cost_text(state: Any, contours: bool, breaklines: bool) -> str:
    """Lo que se calculará antes de exportar y lo que tardará (UI-24): «Antes se calcularán en segundo plano (se puede cancelar) las curvas (no
    están) y las líneas de rotura (están obsoletas): unos 2 s para una rejilla de 40 000 celdas»; nada si no hay que calcular."""
    from ...design import jobs as design_jobs

    parts = []
    total = 0.0
    for wanted, record, worker, what in ((contours, state.contours, design_jobs.DESIGN_CONTOURS, tr("the contour lines")),
                                         (breaklines, state.breaklines, design_jobs.DESIGN_BREAKLINES, tr("the break lines"))):
        if not wanted:
            continue
        why = tr("they are not computed") if record is None else tr("they are not up to date")
        parts.append(tr("{what} ({why})", what=what, why=why))
        total += _seconds(worker, state.cells) or 0.0
    if not parts:
        return ""
    listed = tr("{first} and {second}", first=parts[0], second=parts[1]) if len(parts) == 2 else parts[0]
    seconds = format_number(max(1.0, round(total)), 0)
    return tr("Before exporting, {what} will be computed in the background (it can be cancelled): about {seconds} s for a grid of {cells} cells",
              what=listed, seconds=seconds, cells=format_number(state.cells, 0))


def counts_of(project: Any, state: Any, kinds: Sequence[str], recompute: bool) -> dict[str, int | None]:
    """Cuántas líneas tendrá cada capa de ``kinds`` (``design.breakline_export.known_counts``; ``None``: no se sabe antes de calcular), una
    vez por diálogo para cada superficie, bordes y «Recalcular»; si no se puede leer, ninguna se sabe."""
    from ...design.breakline_export import EXPORT_KINDS, known_counts

    key = (state.surface, wants_edges(kinds), bool(recompute))
    if key not in _CHOICES.counts:
        try:
            _CHOICES.counts[key] = known_counts(project, state, EXPORT_KINDS, recompute=bool(recompute))
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.debug("No se pudo contar las líneas guardadas", exc_info=True)
            _CHOICES.counts[key] = dict.fromkeys(EXPORT_KINDS)
    return {kind: _CHOICES.counts[key].get(kind) for kind in kinds}


def count_texts(counts: dict[str, int | None]) -> tuple[str, str, bool]:
    """Lo que dice el diálogo de las capas (T46; hallazgo 7 del H3; UI-24): cuántas se exportarán, **sin prometer capas vacías** —solo las
    que tendrán líneas si se sabe; si alguna no se sabe antes de calcular, «hasta N; las vacías no se escriben»—, cuáles no se escribirán
    por no tener líneas (vacío si ninguna) y si no saldría ninguna."""
    unknown = any(count is None for count in counts.values())
    empty = [kind for kind, count in counts.items() if count == 0]
    total = len(counts) - len(empty)
    if unknown:
        text = (tr("Up to 1 layer will be exported; if it is empty, it is not written") if total == 1
                else tr("Up to {count} layers will be exported; the empty ones are not written", count=total))
    elif total == 0:
        text = tr("None of the marked layers has lines: there is nothing to export")
    else:
        text = tr("1 layer will be exported") if total == 1 else tr("{count} layers will be exported", count=total)
    told = tr("Without lines, they will not be written: {kinds}", kinds=", ".join(kind_text(kind).lower() for kind in empty)) if empty else ""
    return text, told, not unknown and total == 0


# --- La exportación al terminar los cálculos ----------------------------------------------------------------------------------------------


def _chained(pending: _Pending) -> Callable[..., Any]:
    """El lanzador de los trabajos de ``pending``: el de ``core_provenance``, con su final seguido de :func:`_settled`."""
    from . import core_provenance

    def launch(handle: Any, worker: str, *, on_finish: Callable[[Any], object] | None = None, **values: Any) -> Any:
        pending.waiting.add(handle.uid)

        def finished(result: Any) -> None:
            try:
                if on_finish is not None:
                    on_finish(result)
            finally:
                _settled(pending, handle, result)

        return core_provenance.launch_job(handle, worker, on_finish=finished, **values)

    return launch


def _status(project: Any, uid: str) -> str:
    with project.read() as conn:
        row = conn.execute("SELECT status, status_reason FROM gb_operation WHERE uid = ?", (uid,)).fetchone()
    return "" if row is None else str(row[0])


def _settled(pending: _Pending, handle: Any, result: Any) -> None:
    """Un cálculo de ``pending`` ha terminado: si no terminó bien, no se exportará; cuando no queda ninguno, se exporta (o se dice por qué no)."""
    pending.waiting.discard(handle.uid)
    project = current_project()
    try:
        done = (result.state == _SUCCEEDED and project is not None and str(project.uid) == pending.project_uid
                and _status(project, handle.uid) == "done")
    except (GeoblenderError, sqlite3.Error, OSError):
        done = False
    if not done and not pending.failed:
        pending.failed = (tr("the computation of the contour lines did not finish") if handle.op_type == "des.design_contours"
                          else tr("the computation of the break lines did not finish"))
    if pending.waiting:
        return
    if pending in _PENDING:
        _PENDING.remove(pending)
    if pending.failed:
        project_session.notify(tr("The contour lines and break lines of «{name}» have not been exported: {reason}", name=pending.label,
                                  reason=pending.failed))
        return
    project_session.notify(export_now(project, pending))


def _reason_text(reason: str) -> str:
    """El motivo de un descarte al recortar las roturas de un avance (T37), en el idioma de la interfaz."""
    from ...design.breaklines import discard_text

    texts = {"too_short": tr("shorter than the minimum length"), "too_few_vertices": tr("fewer vertices than the minimum"),
             "advance_without_benching": tr("front without registered benching of its own")}
    return texts.get(reason) or discard_text(reason)


def _advance_lines(project: Any, pending: _Pending) -> tuple[Any, str, str]:
    """Las roturas del MDT del avance de ``pending`` (``reserves.advance_breaklines``), lo que dice de dónde salen la descripción de sus capas
    y lo que se añade al aviso (de dónde salen y lo descartado al recortar, por motivo)."""
    from ...reserves import advance_breaklines

    advance = advance_of(project, pending.version_uid, pending.surface)
    if advance is None:
        raise ValueError(tr("«{name}» is not the elevation model of an advance of the active version", name=pending.label))
    found = advance_breaklines.advance_breaklines(project, advance.version, pending.surface)
    note = advance_breaklines.provenance_note(project, advance.version, advance.trace)
    from ...core.views.card import dataset_title

    with project.read() as conn:
        names = [dataset_title(project, conn, pending.version_uid, name)
                 for name in dict.fromkeys(front.surface for front in advance.trace.fronts if front.surface)]
    told = tr("the berm break lines are those of {sources} clipped to the advanced area",
              sources=", ".join(f"«{name}»" for name in names) or "—")
    if found.discarded:
        why = "; ".join(f"{format_number(count, 0)} {_reason_text(reason)}" for reason, count in found.discarded.items())
        told = tr("{text}; discarded: {why}", text=told, why=why)
    return found.lines, note, told


def export_now(project: Any, pending: _Pending) -> str:
    """Exporta lo de ``pending`` (``design.breakline_export.export_breaklines_gpkg``; del MDT de un avance, con sus roturas recortadas, T37) y
    devuelve lo que se dice (lo escrito o el error; :func:`exported`)."""
    return exported(project, pending)[0]


def exported(project: Any, pending: _Pending) -> tuple[str, bool]:
    """Como :func:`export_now`, y si lo dicho es un aviso: algo no se exportó, o alguna capa pedida salió sin líneas y no se escribió. Las
    vacías se nombran **antes** de la lista de lo escrito, que puede ser larga (T46; hallazgo 7 del H3: la barra de estado la corta)."""
    from ...design import breakline_export

    told = ""
    try:
        extra: dict[str, Any] = {}
        if pending.advance and any(kind in breakline_export.BENCH_KINDS for kind in pending.kinds):
            lines, note, told = _advance_lines(project, pending)
            extra = {"bench_lines": lines, "bench_note": note}
        done = breakline_export.export_breaklines_gpkg(project, pending.version_uid, pending.surface, pending.kinds, pending.target,
                                                       read_only=read_only_dirs(), overwrite=pending.overwrite, label=pending.label,
                                                       **extra)
    except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
        reason = error_text(exc) if isinstance(exc, GeoblenderError) else str(exc)
        return tr("The contour lines and break lines of «{name}» have not been exported: {reason}", name=pending.label, reason=reason), True
    layers = ", ".join(f"{name} ({format_number(count, 0)})" for name, count in done.layers)
    if done.empty:
        text = tr("Contour lines and break lines of «{name}» exported to «{file}»: {written} of {asked} layers; without lines, not written: "
                  "{empty}; written: {layers}", name=pending.label, file=done.target.name, written=len(done.layers),
                  asked=len(done.layers) + len(done.empty), empty=", ".join(_kind_layer(kind) for kind in done.empty), layers=layers)
    else:
        text = tr("Contour lines and break lines of «{name}» exported to «{file}»: {layers}", name=pending.label, file=done.target.name,
                  layers=layers)
    if told:
        text = tr("{text}; {more}", text=text, more=told)
    return text, bool(done.empty)


def _kind_layer(kind: str) -> str:
    from ...gis import layer_catalog

    return layer_catalog.layer(kind).name


def pending_exports() -> tuple[_Pending, ...]:
    """Las exportaciones que esperan a sus cálculos (para las pruebas y al desactivar)."""
    return tuple(_PENDING)


def wants_edges(kinds: Sequence[str]) -> bool:
    """Si ``kinds`` pide los bordes o las plataformas: las roturas, con ``edges`` (T19)."""
    from ...design.breakline_export import EDGE_KINDS

    return any(kind in EDGE_KINDS for kind in kinds)


def effective(state: Any, kinds: Sequence[str]) -> tuple[str, ...]:
    """Lo que se exporta de ``kinds``: sin escalonado registrado, sin la cabeza, el pie ni las rampas (RF-028-17: solo las curvas y los
    bordes); si no queda nada, lo pedido (el rechazo lo dice la orden)."""
    from ...design.breakline_export import BENCH_KINDS

    if state is None or not state.bench_refusal:
        return tuple(kinds)
    return tuple(kind for kind in kinds if kind not in BENCH_KINDS) or tuple(kinds)


# --- La orden -----------------------------------------------------------------------------------------------------------------------------


class GEOBLENDER_OT_gis_export_breaklines(bpy.types.Operator):
    """Contour lines and breaklines of the design to GPKG or DXF"""

    bl_idname = EXPORT_BREAKLINES
    bl_label = "Contour lines and breaklines of the design…"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_options = {"REGISTER"}

    surface: EnumProperty(  # type: ignore[valid-type]
        name="Surface", description="Design surface of the active version whose lines are exported", items=surface_items, options=_FIELD,
        update=follow_surface)
    surface_name: StringProperty(  # type: ignore[valid-type]
        name="Surface name", description="Name of the dataset of the surface (from a script; empty: the one chosen in the list)",
        options={"SKIP_SAVE"})
    contours: BoolProperty(name="Contour lines", description="Layer of the contour lines", default=True, options=_FIELD)  # type: ignore[valid-type]
    index_contours: BoolProperty(name="Index contour lines", description="Layer of the index contour lines", default=True,  # type: ignore[valid-type]
                                 options=_FIELD)
    crest: BoolProperty(name="Bench crests", description="Layer of the crests of the benches", default=True, options=_FIELD)  # type: ignore[valid-type]
    toe: BoolProperty(name="Bench toes", description="Layer of the toes of the benches", default=True, options=_FIELD)  # type: ignore[valid-type]
    ramp: BoolProperty(name="Ramp edges", description="Layer of the edges of the ramps and the haul roads", default=True,  # type: ignore[valid-type]
                       options=_FIELD)
    platform: BoolProperty(name="Platform outlines", description="Layer of the outlines of the platforms of the version", default=True,  # type: ignore[valid-type]
                           options=_FIELD)
    edge_cut: BoolProperty(name="Excavation edges", description="Layer of the edges where the design goes below the terrain",  # type: ignore[valid-type]
                           default=False, options=_FIELD)
    edge_fill: BoolProperty(name="Fill edges", description="Layer of the edges where the design goes above the terrain",  # type: ignore[valid-type]
                            default=False, options=_FIELD)
    file_format: EnumProperty(  # type: ignore[valid-type]
        name="Format", description="Format of the file", items=FORMAT_ITEMS, default="GPKG", options=_FIELD)
    filepath: StringProperty(  # type: ignore[valid-type]
        name="File", description="File to write (never over an input of the project)", subtype="FILE_PATH", options={"SKIP_SAVE"})
    # El último fichero propuesto (T46, como la T45): mientras ``filepath`` sea él, sigue a la superficie elegida (:func:`follow_surface`).
    proposed: StringProperty(options=_HIDDEN)  # type: ignore[valid-type]
    overwrite: BoolProperty(  # type: ignore[valid-type]
        name="Replace", description="Replace the file if it already exists", options=_FIELD)
    recompute: BoolProperty(  # type: ignore[valid-type]
        name="Recompute even if up to date", description="Compute the contour lines and the break lines again before exporting",
        default=False, options=_FIELD)
    show_advanced: BoolProperty(name="Advanced", description="Show the advanced options", default=False, options=_HIDDEN)  # type: ignore[valid-type]
    confirm: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]
    interactive: BoolProperty(default=False, options=_HIDDEN)  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Con un proyecto abierto y una versión activa (RF-028-23, UI-13); exportar no escribe en el proyecto: también en solo lectura."""
        reason = open_reason()
        if reason is None and not scene_versions.active_version():
            reason = tr("There is no active version: the design surfaces are those of a version")
        if reason is not None:
            cls.poll_message_set(reason)
            return False
        return True

    # --- Lo elegido ---

    def kinds(self) -> tuple[str, ...]:
        from ...design.breakline_export import EXPORT_KINDS

        return tuple(kind for kind in EXPORT_KINDS if getattr(self, kind))

    def _picked(self) -> tuple[str, str]:
        """La superficie elegida: el nombre de su dato y el que ve una persona."""
        name = self.surface_name.strip() or str(self.surface or "")
        if not name or name == NONE:
            raise ValueError(tr("Choose the design surface"))
        return name, _CHOICES.labels.get(name, name)

    def _needs(self, state: Any, kinds: Sequence[str]) -> tuple[bool, bool]:
        from ...design import breakline_export

        force = bool(self.recompute)
        contours = any(kind in breakline_export.CONTOUR_KINDS for kind in kinds)
        lines = any(kind in breakline_export.BREAKLINE_KINDS for kind in kinds)
        return (contours and (force or breakline_export.missing_contours(state, kinds)),
                lines and (force or breakline_export.missing_breaklines(state, kinds)))

    def _blocker(self, project: Any, state: Any, kinds: Sequence[str]) -> str:
        """Lo que impide exportar (vacío si nada): ningún tipo, el DXF, roturas que no se pueden calcular (RF-028-17) o calcular en una versión
        que no se puede editar."""
        from ...design import provenance
        from .core_provenance import version_unavailable, write_unavailable

        if not kinds:
            return tr("Mark at least one layer to export")
        kinds = effective(state, kinds)
        if self.file_format not in WRITABLE_FORMATS:
            return tr("DXF: available with spec 023")
        contours, lines = self._needs(state, kinds)
        if lines and state.breakline_refusal:
            return state.breakline_refusal
        if contours or lines:
            reason = write_unavailable() or version_unavailable(provenance.BREAKLINES)
            if reason:
                return tr("The lines have to be computed first and they cannot: {reason}", reason=reason)
        return ""



    # --- El diálogo ---

    def invoke(self, context: Any, event: Any) -> set[str]:
        """Con ``confirm``, la ventana de sustituir el fichero. Si no, las superficies de la versión activa (sin ninguna, dice por qué y no abre
        nada) y el diálogo."""
        self.interactive = getattr(context, "window", None) is not None
        if self.confirm:
            self.overwrite = True
            return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=tr("Replace the file"),
                                                              confirm_text=tr("Replace"))
        project = current_project()
        version = scene_versions.active_version() or ""
        if project is None:
            self.report({"ERROR"}, open_reason() or "")
            return {"CANCELLED"}
        try:
            refresh_surfaces(project, version)
        except (GeoblenderError, sqlite3.Error, OSError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        if not _CHOICES.surfaces:
            self.report({"ERROR"}, _no_surface_text())
            return {"CANCELLED"}
        if str(getattr(self, "surface", "") or "") not in _CHOICES.labels:
            self.surface = _CHOICES.surfaces[0][0]
        if not self.filepath:
            self.filepath = self.proposed = str(export_target(project, str(self.surface)))
        from ..ui import commands

        title = commands.text(commands.catalog().commands[EXPORT_BREAKLINES].label)
        return context.window_manager.invoke_props_dialog(self, width=DIALOG_WIDTH, translate=False, title=title,
                                                          confirm_text=tr("Export the lines"))

    def draw(self, context: Any) -> None:
        from ...design import breakline_export
        from ...gis import layer_catalog

        layout = self.layout
        names = ("surface", "surface_name", *breakline_export.EXPORT_KINDS, "file_format", "filepath", "overwrite", "recompute")
        if self.confirm:
            _wrapped(layout, tr("«{file}» already exists: replace it?", file=Path(self.filepath).name), icon="ERROR")
            draw_footer(layout, EXPORT_BREAKLINES, tr("Replace"), self, names, values={"overwrite": True, "interactive": True, "confirm": False})
            return
        layout.use_property_split = True
        layout.prop(self, "surface", text=tr("Surface"), translate=False)
        project = current_project()
        version = scene_versions.active_version() or ""
        kinds = self.kinds()
        state = None
        try:
            surface, _label = self._picked()
            state = state_of(project, version, surface, wants_edges(kinds)) if project is not None else None
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.debug("No se pudo leer lo guardado de la superficie", exc_info=True)
        box = layout.box()
        box.use_property_split = False
        box.label(text=tr("Layers"), translate=False)
        column = box.column(align=True)
        blocked_bench = bool(state is not None and state.bench_refusal)
        for kind in breakline_export.EXPORT_KINDS:
            row = column.row(align=True)
            row.enabled = not (blocked_bench and kind in breakline_export.BENCH_KINDS)
            row.prop(self, kind, text=kind_text(kind), translate=False)
        if blocked_bench:
            _wrapped(box, state.bench_refusal, icon="INFO")
        row = layout.row(align=True)
        row.prop_enum(self, "file_format", value="GPKG")
        sub = row.row(align=True)
        sub.enabled = False
        sub.prop_enum(self, "file_format", value="DXF")
        layout.label(text=tr("DXF: available with spec 023"), translate=False)
        layout.prop(self, "filepath", text=tr("File"), translate=False)
        layout.prop(self, "overwrite", text=tr("Replace"), translate=False)
        header = layout.row()
        header.use_property_split = False
        header.prop(self, "show_advanced", text=tr("Advanced"), translate=False, emboss=False,
                    icon="DOWNARROW_HLT" if self.show_advanced else "RIGHTARROW")
        if self.show_advanced:
            advanced = layout.column(align=True)
            advanced.use_property_split = False
            advanced.prop(self, "recompute", text=tr("Recompute even if up to date"), translate=False)
            for kind in kinds:
                found = layer_catalog.layer(kind)
                advanced.label(text=tr("{kind}: layer {layer}, ACI colour {aci}", kind=kind_text(kind), layer=found.name, aci=found.aci),
                               translate=False)
        blocker = ""
        if state is not None:
            blocker = self._blocker(project, state, kinds)
            kinds = effective(state, kinds)
            if kinds:
                count, without, nothing = count_texts(counts_of(project, state, kinds, bool(self.recompute)))
                if nothing and not blocker:
                    blocker = count
                else:
                    _wrapped(layout, count)
                if without:
                    _wrapped(layout, without, icon="INFO")
            cost = cost_text(state, *self._needs(state, kinds)) if not blocker else ""
            if cost:
                _wrapped(layout, cost, icon="TIME")
        if blocker:
            _wrapped(layout, blocker, alert=True, icon="ERROR")
        draw_footer(layout, EXPORT_BREAKLINES, tr("Export the lines"), self, names, values={"interactive": bool(self.interactive)},
                    blocked=bool(blocker))

    # --- Exportar ---

    def execute(self, context: Any) -> set[str]:
        """Exporta lo guardado si está al día o, si no, lanza antes los cálculos que faltan y exporta al terminar (véase el módulo)."""
        from ...design import breakline_export
        from ...gis.messages import GisError

        project = current_project()
        version = scene_versions.active_version() or ""
        if project is None or not version:
            self.report({"ERROR"}, open_reason() or tr("There is no active version: the design surfaces are those of a version"))
            return {"CANCELLED"}
        if self.file_format not in WRITABLE_FORMATS:
            self.report({"ERROR"}, tr("DXF: available with spec 023"))
            return {"CANCELLED"}
        kinds = self.kinds()
        shown = self.filepath.strip()
        try:
            if not _CHOICES.labels and not self.surface_name.strip():
                refresh_surfaces(project, version)
            surface, label = self._picked()
            if not shown:
                raise ValueError(tr("Choose the file to export to"))
            target = breakline_export.check_gpkg_target(Path(bpy.path.abspath(shown)), project=project, read_only=read_only_dirs(),
                                                        overwrite=bool(self.overwrite))
            _CHOICES.states.clear()  # lo guardado, leído otra vez: puede haber cambiado desde el diálogo
            _CHOICES.advances.clear()
            state = state_of(project, version, surface, wants_edges(kinds))
            blocker = self._blocker(project, state, kinds)
            if blocker:
                raise ValueError(blocker)
            kinds = effective(state, kinds)
            contours, lines = self._needs(state, kinds)
            pending = _Pending(str(project.uid), version, surface, label, kinds, target, bool(self.overwrite),
                               advance=bool(getattr(state, "bench_apart", False)))
            if not contours and not lines:
                text, warn = exported(project, pending)
                self.report({"WARNING"} if warn else {"INFO"}, text)
                return {"FINISHED"}
            self._launch(project, pending, contours, lines)
        except GisError as exc:
            window = getattr(context, "window", None) or _first_window()
            if exc.code == "gis.export_target_exists" and self.interactive and window is not None:
                self.report({"WARNING"}, error_text(exc))
                _invoke_later(EXPORT_BREAKLINES, window, confirm=True, surface_name=self._safe_surface(),
                              **{kind: bool(getattr(self, kind)) for kind in breakline_export.EXPORT_KINDS}, file_format=self.file_format,
                              filepath=shown, recompute=bool(self.recompute))
            else:
                self.report({"ERROR"}, error_text(exc))
            return {"CANCELLED"}
        except (GeoblenderError, sqlite3.Error, OSError, ValueError, RuntimeError) as exc:
            self.report({"ERROR"}, error_text(exc) if isinstance(exc, GeoblenderError) else str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, tr("Computing the lines of «{name}»: they will be exported to «{file}» when they finish", name=label,
                                 file=target.name))
        return {"FINISHED"}

    def _safe_surface(self) -> str:
        try:
            return self._picked()[0]
        except ValueError:
            return ""

    def _launch(self, project: Any, pending: _Pending, contours: bool, lines: bool) -> None:
        """Lanza los cálculos que faltan con :func:`_chained`; si uno no se puede lanzar, no queda nada esperando."""
        from .des_breaklines import start_breaklines
        from .des_contours import start_design_contours

        launch = _chained(pending)
        _PENDING.append(pending)
        try:
            if contours:
                start_design_contours(project, pending.surface, version=pending.version_uid, launch=launch)
            if lines:
                start_breaklines(project, pending.surface, version=pending.version_uid, edges=wants_edges(pending.kinds),
                                 launch=launch)
        except BaseException:
            pending.failed = pending.failed or tr("a computation could not be started")
            if not pending.waiting and pending in _PENDING:
                _PENDING.remove(pending)
            raise


def unregister() -> None:
    """Al desactivar Geoblender: sin listas ni exportaciones pendientes retenidas (principio 8)."""
    vars(_CHOICES).update(vars(_Choices()))
    _PENDING.clear()


classes: tuple[type, ...] = (GEOBLENDER_OT_gis_export_breaklines,)
"""T23: «Curvas y líneas de rotura del diseño…» (R-61)."""

__all__ = ["EXPORT_BREAKLINES", "FORMAT_ITEMS", "AdvanceSource", "GEOBLENDER_OT_gis_export_breaklines", "kind_text", "classes", "cost_text",
           "advance_of", "count_texts", "counts_of", "effective", "export_now", "export_target", "exported", "follow_surface", "pending_exports",
           "refresh_surfaces", "state_of", "surface_items", "unregister", "wants_edges"]
