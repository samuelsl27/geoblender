# SPDX-License-Identifier: GPL-3.0-or-later
"""La vista previa de los destinos del estéril y del balance de tierras en la Vista 3D (spec 031, T27; HU-031-1, HU-031-3; RF-031-21, RF-031-07, RF-031-08, RF-031-16; plan 031 §5.5; UI-11, UI-12, UI-16, UI-17,
UI-31; HT-2; comprobación manual en la T38).

Con ella activa (la pedirán el botón «Vista previa» de «Escombrera por tongadas…» y el «Calcular» del balance y del estado de los destinos, T29 a T31), la Vista 3D enseña, encima de la escena y **sin escribir nada en el
proyecto ni crear objetos** (como la vista previa del plan, ``bl.draw.plan``, de la que sigue el patrón y reutiliza los lotes, la leyenda y el resumen: :class:`bl.draw.design.Built`):

- **los perímetros de los destinos con su prioridad** (:func:`perimeter_key`: **un color por el orden de la prioridad**, el primero para el que se rellena primero, y su rótulo «nombre · prioridad n»: el color
  nunca es la única señal, UI-31);
- **lo que las restricciones les quitan** (:data:`LOST`: **rayas** en naranja dentro del perímetro, y el rótulo con el nombre de la zona y los m² sin relleno; tras «Calcular», también la capacidad que quita si
  fuera la única);
- **las depresiones que crea el relleno** (:data:`DEPRESSION`: una cruz en la celda más baja, y su rótulo con su volumen y su profundidad: un hallazgo, nada se corrige);
- **tras calcular el balance, por periodo, lo colocado y el déficit** en la leyenda (una fila por periodo: **«cabe»** o **«no cabe: déficit … y K máximo …»**, o «sin K», con su color pero siempre con su texto) y, en cada
  perímetro, lo colocado hasta el último periodo de su capacidad.

**La vista se encuadra una vez** (UI-12; como la del plan): al acabar de construirse por primera vez la Vista 3D desde la que se activó se encuadra en la caja de lo que dibuja
(``design.dump_preview.extent``); rehacerla al cambiar un campo no vuelve a encuadrar, y al quitarla la vista **vuelve a como estaba** —salvo que la persona la haya movido entretanto—.

**La leyenda va anclada a una esquina** y **no tapa la vista** (UI-12): abajo a la derecha, y si tiene más filas de las que caben por debajo del centro de la región (:func:`fit_legend`), se corta con una fila
«… y N más»; el resumen, arriba a la izquierda y también por debajo del centro. No impide orbitar, hacer zoom ni seleccionar: son manejadores de dibujo sin ninguna ventana ni modal propios.

Aquí **no se calcula nada de minería**: lo dice ``design.dump_preview`` (que solo lee lo preparado y calculado) y ``reserves.balance_preview`` (la tabla del balance reordenada) y este módulo lo dibuja. Lo que se
dibuja se construye sin ``gpu`` y se prueba en sus lotes (``docs/trampas.md`` §3), **por pasos** de :data:`STEP_BUDGET_S` s con el temporizador (:func:`tick`). Se **quita** (:func:`disable`) al pulsar su control otra
vez, **al cancelar** la orden, al cerrarla o crearla, **al cambiar de proyecto o de versión**, **al conmutar a la interfaz de Blender** (``bl.ui.switcher.add_blender_hook``) y al desactivar Geoblender
(:func:`unregister`, principio 8): ninguna sobrevive a eso (UI-11). Un error al dibujar se registra una vez y deja de dibujar. Las posiciones son locales respecto al GeoOrigin (float64 hasta el último paso, ADR-0005).
**No se importa al habilitar la extensión**: la importa la orden que la activa y :func:`bl.draw.unregister` la quita si está importada.
"""

from __future__ import annotations

import dataclasses
import logging
import sys
import time
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import blf
import bpy
import gpu
import numpy as np

from ...core.georef import world_to_local
from ...core.i18n import format_number, language, tr
from ...design import dump_preview
from ...reserves import balance_preview
from ..scene import phase_views, project_session
from ..scene import versions as scene_versions
from . import constraints, design as design_draw, dh_overlay, entity
from .constraints import Batch, Label
from .dh_overlay import LegendRow

__all__ = [
    "DEPRESSION", "DEPRESSION_COLOR", "DEFICIT_COLOR", "FITS_COLOR", "LOST", "LOST_COLOR", "DumpAsk", "Request", "Shown", "build_steps", "building", "built", "current", "disable", "drawing", "enable",
    "enabled", "fit_legend", "on_project_changed", "on_version_changed", "perimeter_key", "preview", "rebuild", "register", "replace", "tick", "unregister",
]

LOGGER = logging.getLogger("geoblender.bl.draw")

LOST = "dump_lost"
DEPRESSION = "dump_depression"
"""Las claves (con el papel ``constraints.OUTLINE``) de los lotes de lo que quitan las restricciones y de las depresiones. Los perímetros llevan una clave por color: :func:`perimeter_key`."""

STEP_BUDGET_S = constraints.STEP_BUDGET_S
"""Lo que dura como mucho cada paso de la construcción (ninguna llamada de más de 0,05 s: el de ``constraints`` es de 15 ms)."""
TICK_BUDGET_S = constraints.TICK_BUDGET_S
TICK_INTERVAL_S = constraints.TICK_INTERVAL_S
"""Lo que avanza como mucho cada llamada del temporizador y la espera entre dos."""

LOST_COLOR: constraints.Color = (1.0, 0.60, 0.10, 0.95)
DEPRESSION_COLOR: constraints.Color = (1.0, 0.25, 0.55, 1.0)
FITS_COLOR: constraints.Color = (0.50, 0.82, 0.54, 1.0)
DEFICIT_COLOR: constraints.Color = (0.95, 0.20, 0.20, 1.0)
PERIMETER_PX = 2.5
HATCH_PX = constraints.HATCH_PX
DEPRESSION_PX = 3.0
DEPRESSION_RANK = 3
DUMP_RANK = 2
LOST_RANK = 1
"""El rango de los nombres (el que se salta si cae sobre otro: ``design.label_layout``): primero las depresiones, luego los perímetros y, al final, las zonas."""
COLORS = len(phase_views.PALETTE)
"""Los colores por orden de la prioridad (los de las fases y los periodos de la escena): con más destinos que colores vuelve al primero."""


def perimeter_key(rank: int) -> str:
    """La clave del lote de los perímetros de orden de prioridad ``rank`` (su color es el del orden, módulo el largo de la paleta)."""
    return f"dump_perimeter_{int(rank) % COLORS}"


def _ranked_color(key: str) -> constraints.Color:
    return phase_views.color_of(int(key.rsplit("_", 1)[1]))


# --- Los datos de lo que se prepara -----------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class DumpAsk:
    """Lo que se previsualiza: los destinos que se preparan (``jobs``: sus :class:`~design.dump_model.DumpJob`; vacío si solo se previsualiza el balance), si ya se calcularon sus resultados
    (``outcomes``: :class:`~design.dump_model.DumpOutcome` por código de destino) y, si ya se calculó, el balance (``balance``: lo que da ``reserves.balance_store``, con ``table``, ``periods`` por código y
    ``name``). Al menos uno de los dos. ``version``: la versión sobre la que se prepara (``uid`` y ``code``; ``None``: ninguna); ``surface``: el nombre de la superficie de partida sobre la que se dibuja;
    ``zone_names`` y ``dump_names``: el nombre de cada zona y de cada destino por su código (UI-08: ninguna clave a la vista)."""

    jobs: tuple[Any, ...] = ()
    outcomes: Mapping[str, Any] = field(default_factory=dict)
    balance: Any = None
    version: Any = None
    surface: str = ""
    zone_names: Mapping[str, str] = field(default_factory=dict)
    dump_names: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "jobs", tuple(self.jobs))
        if not self.jobs and self.balance is None:
            raise ValueError("la vista previa de los destinos es de los destinos que se preparan o de su balance: al menos uno de los dos")

    @classmethod
    def of_prepared(cls, prepared: Sequence[Any], outcomes: Mapping[str, Any] | None = None, balance: Any = None, zone_names: Mapping[str, str] | None = None) -> DumpAsk:
        """La vista previa de las preparaciones ``prepared`` (:class:`~design.dump_store.PreparedDump`: la versión y la superficie de partida son las de la primera)."""
        first = prepared[0]
        return cls(tuple(item.job for item in prepared), dict(outcomes or {}), balance, first.version, str(first.start_surface), dict(zone_names or {}))

    @property
    def version_uid(self) -> str | None:
        """La versión sobre la que se prepara (``None`` si no tiene)."""
        return None if self.version is None else str(self.version.uid)

    @property
    def version_code(self) -> str:
        """Su código (``""`` si no tiene versión)."""
        return "" if self.version is None else str(self.version.code)


@dataclass(frozen=True, eq=False)
class Request:
    """Lo que se construye: el proyecto, la versión (``None``: ninguna) y su código, lo que se previsualiza, el idioma de los textos y el sello de lo que se lee."""

    project: Any
    version_uid: str | None
    version_code: str
    ask: DumpAsk
    language: str
    stamp: tuple[Any, ...]


@dataclass(frozen=True, eq=False)
class Shown:
    """Lo que dieron los datos de dominio para lo que se dibuja: los destinos (``design.dump_preview.DumpsPreview``; ``None`` si solo se previsualiza el balance) y el balance
    (``reserves.balance_preview.BalancePreview``; ``None`` sin él)."""

    dumps: Any
    balance: Any


# --- Funciones puras (sin gpu) ----------------------------------------------------------------------


def fit_legend(rows: Sequence[LegendRow], size: tuple[float, float], scale: float) -> Sequence[LegendRow]:
    """Las filas de la leyenda que caben **por debajo del centro** de una región de ``size`` px con la escala ``scale`` (UI-12: la leyenda va anclada a la esquina de abajo y no tapa la vista): las
    mismas ``rows`` si caben; si no, las primeras (el título entre ellas) y una última fila «… y N más». Con tan poco sitio que no cabrían dos, deja dos."""
    row, margin, pad = dh_overlay.ROW_PX * scale, dh_overlay.MARGIN_PX * scale, dh_overlay.PAD_PX * scale
    room = int((size[1] / 2.0 - margin - pad) // row)
    if len(rows) <= room:
        return rows
    keep = max(room, 2) - 1
    return (*rows[:keep], LegendRow(tr("… and {count} more rows", count=len(rows) - keep)))


def _hex(color: constraints.Color) -> str:
    return entity._hex(color)


def _m3(value: float) -> str:
    return format_number(value, 0)


def _kind_text(kind: str) -> str:
    return tr("Fill of a pit") if kind == "hole" else tr("Exterior waste dump")


def _readable(ground: Any) -> Any:
    """``ground`` con el nombre de su superficie como lo escribió la persona, no el estable de su dato (``gis_dtm_partida``): la leyenda no enseña una clave interna (UI-08)."""
    if ground is None:
        return None
    from ...core.views.card import readable_name  # al dibujar: no al habilitar

    return dataclasses.replace(ground, name=readable_name(ground.name), asked=readable_name(ground.asked) if ground.asked else "")


# --- Construir --------------------------------------------------------------------------------------


def _without_version(request: Request) -> tuple[design_draw.Built, None]:
    """Lo que dibuja la vista previa de los destinos sin versión activa: nada, y lo dice."""
    lines = constraints.Built(request.version_uid, request.version_code, "", "", (), (), (LegendRow(tr("Preview of the dumps")), LegendRow(tr("No active version: nothing to preview"))), request.stamp)
    notice = tr("There is no active version: the preview of the dumps needs one")
    return design_draw.Built(lines, None, (), ((notice, True),)), None


def _dump_names(ask: DumpAsk, found: Any) -> dict[str, str]:
    """El nombre de cada destino por su código: el de los destinos que se preparan y, además, los que dio quien pide la vista previa."""
    names = {} if found is None else {item.code: item.name for item in found.dumps}
    names.update(ask.dump_names)
    return names


def _period_row(item: Any) -> LegendRow:
    """La fila de un periodo del balance: lo colocado y si cabe, **con su texto** (UI-31: el color no va solo)."""
    placed = _m3(item.placed_m3)
    if item.fits is None:
        return LegendRow(tr("«{period}» · without K: nothing is placed", period=item.name))
    if item.fits:
        return LegendRow(tr("«{period}» · placed {placed} m³ · fits", period=item.name, placed=placed), _hex(FITS_COLOR))
    if item.kmax is None:
        return LegendRow(tr("«{period}» · placed {placed} m³ · does not fit: deficit {deficit} m³ · no K fits", period=item.name, placed=placed, deficit=_m3(item.deficit_m3 or 0.0)), _hex(DEFICIT_COLOR))
    from ...reserves.balance_model import k_text  # al dibujar un balance: habilitar no carga el cálculo

    return LegendRow(tr("«{period}» · placed {placed} m³ · does not fit: deficit {deficit} m³ · maximum K {kmax}", period=item.name, placed=placed, deficit=_m3(item.deficit_m3 or 0.0),
                        kmax=k_text(item.kmax).shown(language())), _hex(DEFICIT_COLOR))


def _legend(request: Request, shown: Shown, ground: Any, drawn: set[str]) -> tuple[LegendRow, ...]:
    version = request.version_code or tr("No version")
    rows = [LegendRow(tr("Preview of the dumps · {version}", version=version))]
    found, balance = shown.dumps, shown.balance
    if found is not None:
        for dump in found.dumps:
            rows.append(LegendRow(tr("«{name}» · priority {priority} · {kind} · {area} m²", name=dump.name, priority=dump.priority, kind=_kind_text(dump.kind), area=_m3(dump.area_m2)),
                                  _hex(_ranked_color(perimeter_key(dump.rank)))))
        if LOST in drawn:
            rows.append(LegendRow(tr("Without fill because of restrictions ({count}): hatched", count=len(found.lost)), _hex(LOST_COLOR)))
        if DEPRESSION in drawn:
            if found.depressions_total > len(found.depressions):
                rows.append(LegendRow(tr("Closed depressions created ({count}); the {shown} biggest are marked", count=found.depressions_total, shown=len(found.depressions)), _hex(DEPRESSION_COLOR)))
            else:
                rows.append(LegendRow(tr("Closed depressions created ({count})", count=found.depressions_total), _hex(DEPRESSION_COLOR)))
    if balance is not None:
        rows.extend(_period_row(item) for item in balance.periods)
    if found is not None:
        rows.extend(constraints.surface_rows(_readable(ground)))
    return tuple(rows)


def _summary(request: Request, shown: Shown) -> tuple[tuple[str, bool], ...]:
    version = request.version_code or tr("No version")
    lines: list[tuple[str, bool]] = []
    found, balance = shown.dumps, shown.balance
    if found is not None:
        if len(found.dumps) == 1:
            lines.append((tr("Preview of the dumps in {version}: 1 perimeter with its priority (1 is filled first). It writes nothing to the project.", version=version), False))
        else:
            lines.append((tr("Preview of the dumps in {version}: {count} perimeters with their priority (1 is filled first). It writes nothing to the project.", version=version, count=len(found.dumps)), False))
        if len(found.lost) == 1:
            lines.append((tr("1 restriction takes fill away from the perimeters (hatched)"), False))
        elif found.lost:
            lines.append((tr("{count} restrictions take fill away from the perimeters (hatched)", count=len(found.lost)), False))
        if found.depressions_total == 1:
            lines.append((tr("The fill creates 1 closed depression: nothing is corrected, check the profile, the support or the sinks"), True))
        elif found.depressions_total:
            lines.append((tr("The fill creates {count} closed depressions: nothing is corrected, check the profile, the support or the sinks", count=found.depressions_total), True))
    if balance is not None:
        if found is None:
            lines.append((tr("Preview of the earth balance «{name}» in {version}: what is placed and the deficit of each period. It writes nothing to the project.", name=balance.name, version=version), False))
        if not balance.complete:
            lines.append((tr("The balance gives no deficit: a K is missing, and none is assumed"), True))
        elif balance.first_deficit:
            first = next(item for item in balance.periods if item.period == balance.first_deficit)
            lines.append((tr("The waste does not fit in «{period}»: accumulated deficit of {deficit} m³", period=first.name, deficit=_m3(first.deficit_m3 or 0.0)), True))
        else:
            lines.append((tr("The waste fits in the dumps"), False))
    return tuple(lines)


def _label_steps(named: Sequence[tuple[str, tuple[float, float], constraints.Color, int, str]], ground: Any, origin: Any, budget_s: float) -> Generator[None, None, list[Label]]:
    """Los nombres con su sitio sobre ``ground`` (a la cota del GeoOrigin sin ella)."""
    if not named:
        return []
    places = np.array([place for _text, place, _color, _rank, _align in named], dtype=np.float64).reshape(-1, 2)
    spots = yield from constraints.drape_points_steps(places, ground, origin, budget_s=budget_s)
    return [Label(text, (float(x), float(y), float(z)), color, rank, align) for (text, _place, color, rank, align), (x, y, z) in zip(named, spots.tolist(), strict=True)]


def _dump_text(dump: Any, balance: Any) -> str:
    """El rótulo de un perímetro: su nombre y su prioridad y, si el balance ya se calculó, lo colocado hasta el último periodo de su capacidad."""
    text = tr("«{name}» · priority {priority}", name=dump.name, priority=dump.priority)
    if balance is None:
        return text
    try:
        total = balance.total(dump.code)
    except KeyError:
        return text
    return tr("{text} · placed {placed} of {capacity} m³", text=text, placed=_m3(total.placed_m3), capacity=_m3(total.capacity_m3))


def _lost_text(item: Any) -> str:
    text = tr("«{zone}» · {area} m² without fill", zone=item.name, area=_m3(item.area_m2)) if item.area_m2 > 0.0 else tr("«{zone}» · without fill in the spill", zone=item.name)
    if item.alone_m3 is not None:
        text = tr("{text} · {capacity} m³ of capacity if it were the only one", text=text, capacity=_m3(item.alone_m3))
    return text


def _build(request: Request, budget_s: float) -> Generator[None, None, tuple[design_draw.Built, Shown | None]]:
    """Los pasos que construyen lo que dibuja la vista previa para ``request``. El resultado es el ``StopIteration.value``: lo que se dibuja (un :class:`bl.draw.design.Built`) y lo que dieron los datos de
    dominio (:class:`Shown`; ``None`` sin versión activa)."""
    if request.version_uid is None:
        return _without_version(request)
    ask, project = request.ask, request.project
    origin = project.origin
    found = None
    if ask.jobs:
        found = yield from dump_preview.dumps_preview_steps(ask.jobs, ask.outcomes, zone_names=ask.zone_names, language=request.language)
    yield
    balance = None
    if ask.balance is not None:
        balance = balance_preview.balance_preview(ask.balance.table, period_names=ask.balance.periods, dump_names=_dump_names(ask, found), name=ask.balance.name)
    yield
    shown = Shown(found, balance)
    ground = None
    batches: list[Batch] = []
    drawn: set[str] = set()
    named: list[tuple[str, tuple[float, float], constraints.Color, int, str]] = []
    if found is not None:
        ground = yield from constraints.ground_steps(project, ask.surface, request.version_uid, budget_s=budget_s)
        arm = max(constraints.POINT_ARM_M, entity.POINT_ARM_CELLS * found.cell_m)
        pieces: dict[str, tuple[constraints.Color, float, list[np.ndarray]]] = {LOST: (LOST_COLOR, HATCH_PX, [item.hatch for item in found.lost]),
                                                                              DEPRESSION: (DEPRESSION_COLOR, DEPRESSION_PX, [entity.cross_segments([item.place for item in found.depressions], arm)])}
        for dump in found.dumps:
            key = perimeter_key(dump.rank)
            pieces.setdefault(key, (_ranked_color(key), PERIMETER_PX, []))[2].append(design_draw.ring_segments(dump.rings))
        order = [LOST, *sorted(key for key in pieces if key.startswith("dump_perimeter_")), DEPRESSION]
        for key in order:
            color, width, parts = pieces[key]
            batch = yield from entity._drape(parts, key, color, width, ground, origin, budget_s)
            if batch is not None:
                batches.append(batch)
                drawn.add(key)
        for dump in found.dumps:
            named.append((_dump_text(dump, balance), dump.anchor, phase_views.color_of(dump.rank), DUMP_RANK, "left"))
        for item in found.lost:
            named.append((_lost_text(item), item.anchor, LOST_COLOR, LOST_RANK, "left"))
        for item in found.depressions:
            named.append((tr("Depression in «{dump}»: {volume} m³, {depth} m deep", dump=item.dump_name, volume=_m3(item.volume_m3), depth=format_number(item.depth_m, 2)), item.place, DEPRESSION_COLOR,
                          DEPRESSION_RANK, "left"))
    labels = yield from _label_steps(named, ground, origin, budget_s)
    lines = constraints.Built(request.version_uid, request.version_code, "", "" if ground is None else ground.name, tuple(batches), tuple(labels), _legend(request, shown, ground, drawn), request.stamp)
    return design_draw.Built(lines, None, (), _summary(request, shown)), shown


def build_steps(request: Request, *, budget_s: float = STEP_BUDGET_S) -> Generator[None, None, design_draw.Built]:
    """:func:`_build` sin lo que dieron los datos de dominio: el resultado es solo lo que se dibuja (un :class:`bl.draw.design.Built`)."""
    built_view, _shown = yield from _build(request, budget_s)
    return built_view


# --- Activar y quitar -------------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class _Restore:
    """Cómo estaba la Vista 3D antes de encuadrarla (``saved``) y cómo quedó (``applied``), para devolverla al quitar la vista previa si nadie la movió."""

    target: Any
    saved: tuple[Any, ...]
    applied: tuple[Any, ...]


def _view_state(target: Any) -> tuple[Any, ...]:
    """Lo que cambia ``bl.ui.views.frame_box`` de una Vista 3D: dónde mira, a qué distancia, la proyección y el recorte (planos cercano y lejano)."""
    rv3d, space = target.rv3d, target.space
    return (tuple(float(c) for c in rv3d.view_location), float(rv3d.view_distance), str(rv3d.view_perspective), float(space.clip_start), float(space.clip_end))


def _same_view(one: tuple[Any, ...], other: tuple[Any, ...]) -> bool:
    return one[2] == other[2] and all(abs(a - b) <= 1e-4 * max(1.0, abs(a)) for a, b in zip((*one[0], one[1], one[3], one[4]), (*other[0], other[1], other[3], other[4]), strict=True))


def _frame_once(shown: Shown | None) -> None:
    """Encuadra, **una vez por activación**, la Vista 3D de destino en la caja de lo que dibuja la vista previa (``dump_preview.extent``, en locales) y anota cómo estaba para devolverla
    (:func:`_restore_view`). Sin Vista 3D (un guion, ``blender -b``), sin nada que dibujar o con una vista que ya no existe, no hace nada ni falla."""
    if _STATE.framed:
        return
    _STATE.framed = True
    target, request = _STATE.target, _STATE.request
    box = None if shown is None or shown.dumps is None else dump_preview.extent(shown.dumps)
    if target is None or request is None or box is None:
        return
    try:
        from ..ui import views as ui_views  # al usarlo: bl.ui importa bl.draw

        origin = request.project.origin
        local = world_to_local(np.array([[box[0], box[1], float(origin.z0)], [box[2], box[3], float(origin.z0)]], dtype=np.float64), origin)
        xy = (float(local[0, 0]), float(local[0, 1]), float(local[1, 0]), float(local[1, 1]))
        if xy[2] - xy[0] < 1.0 or xy[3] - xy[1] < 1.0:  # un solo punto o una línea recta: algo de contorno alrededor
            xy = (xy[0] - 25.0, xy[1] - 25.0, xy[2] + 25.0, xy[3] + 25.0)
        saved = _view_state(target)
        ui_views.frame_box(target, bpy.context, xy)
        _STATE.restore = _Restore(target, saved, _view_state(target))
    except (ReferenceError, AttributeError, RuntimeError, ValueError, TypeError):
        LOGGER.debug("No se pudo encuadrar la vista en la vista previa de los destinos", exc_info=True)


def _restore_view(restore: _Restore | None) -> None:
    """Devuelve la Vista 3D a como estaba antes de encuadrarla (:func:`_frame_once`) **si nadie la movió desde entonces** (si no, deja lo que hizo la persona); un fallo no impide quitar la vista previa."""
    if restore is None:
        return
    try:
        if not _same_view(_view_state(restore.target), restore.applied):
            return
        rv3d, space = restore.target.rv3d, restore.target.space
        rv3d.view_location = restore.saved[0]
        rv3d.view_distance = restore.saved[1]
        space.clip_start, space.clip_end = restore.saved[3], restore.saved[4]
        restore.target.area.tag_redraw()
    except (ReferenceError, AttributeError, RuntimeError, ValueError, TypeError):
        LOGGER.debug("No se pudo devolver la vista a como estaba", exc_info=True)


class _State:
    """Lo de la sesión (no se guarda en el ``.blend``)."""

    def __init__(self) -> None:
        self.enabled = False
        self.handles: list[Any] = []
        self.built: design_draw.Built | None = None
        self.steps: Generator[None, None, tuple[design_draw.Built, Shown | None]] | None = None
        self.request: Request | None = None
        self.ask: DumpAsk | None = None
        self.preview: Shown | None = None
        self.undo: list[Callable[[], object]] = []
        self.failed = False
        self.target: Any = None
        self.framed = False
        self.restore: _Restore | None = None


_STATE = _State()


def enabled() -> bool:
    """Si la vista previa está activa."""
    return _STATE.enabled


def drawing() -> bool:
    """Si los manejadores de dibujo están puestos."""
    return bool(_STATE.handles)


def building() -> bool:
    """Si quedan pasos por dar para construirla."""
    return _STATE.steps is not None


def built() -> design_draw.Built | None:
    """Lo último construido (se dibuja mientras se rehace); ``None`` si no hay."""
    return _STATE.built


def current() -> DumpAsk | None:
    """Lo que se previsualiza ahora; ``None`` si no está activa."""
    return _STATE.ask


def preview() -> Shown | None:
    """Lo último que dieron ``design.dump_preview`` y ``reserves.balance_preview``; ``None`` si no hay."""
    return _STATE.preview


def _fail(what: str) -> None:
    _STATE.failed = True
    LOGGER.exception("No se pueden dibujar %s de la vista previa de los destinos: se apaga", what)


def _draw_view() -> None:
    """El manejador ``POST_VIEW`` de cada Vista 3D: los lotes de líneas."""
    if _STATE.failed or _STATE.built is None:
        return
    try:
        ready = design_draw.region_ready()
        if ready is None:
            return
        _space, region, rv3d = ready
        lines = _STATE.built.lines
        if lines.batches:
            constraints.draw_lines(lines, view_matrix=gpu.matrix.get_model_view_matrix(), projection_matrix=gpu.matrix.get_projection_matrix(), perspective=bool(rv3d.is_perspective),
                                   view_distance=float(rv3d.view_distance), viewport_size=(float(region.width), float(region.height)),
                                   pixel_size=float(bpy.context.preferences.system.pixel_size))
    except Exception:  # una traza por fotograma no ayuda a nadie
        _fail("las líneas")


def _draw_pixels() -> None:
    """El manejador ``POST_PIXEL`` de cada Vista 3D: los nombres, la leyenda (cortada para que no pase del centro: :func:`fit_legend`) y el resumen."""
    if _STATE.failed or _STATE.built is None:
        return
    try:
        ready = design_draw.region_ready()
        if ready is None:
            return
        space, region, rv3d = ready
        context = bpy.context
        scale = float(context.preferences.system.ui_scale)
        size = (float(region.width), float(region.height))
        covered = design_draw.toolbar_covered_px(space, context.area, bool(context.preferences.system.use_region_overlap))
        blf.size(dh_overlay.FONT_ID, dh_overlay.FONT_PX * scale)
        drawn = _STATE.built
        legend = fit_legend(drawn.lines.legend, size, scale)
        if legend is not drawn.lines.legend:
            drawn = dataclasses.replace(drawn, lines=dataclasses.replace(drawn.lines, legend=tuple(legend)))
        items = design_draw.screen_items(drawn, np.array(rv3d.perspective_matrix), size, measure=design_draw.measure, scale=scale, covered_px=covered)
        if items:
            dh_overlay.paint(items, size, scale=scale)
    except Exception:  # una traza por fotograma no ayuda a nadie
        _fail("el resumen y la leyenda")


def _close_steps() -> None:
    steps, _STATE.steps = _STATE.steps, None
    if steps is not None:
        steps.close()


def rebuild(project: Any = None) -> None:
    """Empieza a construir de nuevo lo que dibuja la vista previa para lo que se previsualiza (:func:`current`) en el proyecto de la sesión (o ``project``), y deja un temporizador que da los pasos
    (:func:`tick`); lo anterior se sigue dibujando hasta que acabe. Lo que se construía a mitad se cierra. Sin proyecto o sin nada que previsualizar, no dibuja nada."""
    project = project or project_session.current()
    _close_steps()
    if project is None or _STATE.ask is None:
        _STATE.built = None
        return
    wanted = _STATE.ask
    request = Request(project, wanted.version_uid, wanted.version_code, wanted, language(), ())
    _STATE.request = request
    _STATE.steps = _build(request, STEP_BUDGET_S)
    if not bpy.app.timers.is_registered(tick):
        bpy.app.timers.register(tick, first_interval=TICK_INTERVAL_S, persistent=True)


def tick() -> float | None:
    """El temporizador: da pasos de la construcción durante :data:`TICK_BUDGET_S` s como mucho; devuelve cuándo volver (``None``: acabó o no hay nada que construir). Al acabar deja lo construido a la
    vista. Si falla un paso (la versión o una superficie que ya no están…), avisa con el motivo y quita la vista previa."""
    steps = _STATE.steps
    if steps is None:
        return None
    started = time.perf_counter()
    try:
        while time.perf_counter() - started < TICK_BUDGET_S:
            next(steps)
    except StopIteration as done:
        if _STATE.steps is steps:
            _STATE.steps = None
            _STATE.built, _STATE.preview = done.value
            _frame_once(_STATE.preview)
            design_draw.redraw()
        return None
    except Exception as exc:  # noqa: BLE001 - lo dice el aviso y el registro
        LOGGER.warning("No se pudo preparar la vista previa de los destinos", exc_info=True)
        project_session.notify(tr("The preview of the dumps could not be prepared: {detail}", detail=design_draw.error_text(exc)))
        disable()
        return None
    return TICK_INTERVAL_S


def on_version_changed() -> None:
    """Lo que se apunta en ``bl.scene.versions``: con otra versión activa que la de lo que se prepara, la quita (lo preparado es de una versión: UI-11)."""
    if not _STATE.enabled:
        return
    shown = scene_versions.active()
    request = _STATE.request
    wanted = None if request is None else request.version_uid
    if wanted is not None and (shown is None or shown.uid != wanted):
        disable()


def on_project_changed(project: Any) -> None:
    """Lo que se apunta en ``bl.scene.project_session``: cerrar el proyecto o abrir otro la quita."""
    request = _STATE.request
    if _STATE.enabled and (project is None or request is None or project is not request.project):
        disable()


def _listen() -> None:
    """Apunta lo que la quita y cómo deshacerlo."""
    from ..ui import switcher  # al usarlo: bl.ui importa bl.draw

    scene_versions.add_listener(on_version_changed)
    project_session.add_listener(on_project_changed)
    switcher.add_blender_hook(disable)
    _STATE.undo += [
        lambda: scene_versions.remove_listener(on_version_changed),
        lambda: project_session.remove_listener(on_project_changed),
        lambda: switcher.remove_blender_hook(disable),
    ]


def _quit_the_others() -> None:
    """Quita las otras vistas previas de la Vista 3D (comparten el resumen y la esquina de la leyenda: solo una a la vez): la de diseño, la de una entidad y, si está importada, la del plan."""
    design_draw.disable()
    entity.disable()
    other = sys.modules.get(f"{__package__}.plan")
    if other is not None:
        other.disable()


def enable(wanted: DumpAsk) -> None:
    """Activa la vista previa de ``wanted`` (los destinos que se preparan y su balance): quita las demás vistas previas si estaban, pone los manejadores de dibujo, apunta lo que la quita y empieza a
    construirla (:func:`rebuild`). Ya activa, la cambia por ``wanted`` (:func:`replace`). Sin proyecto abierto, ``RuntimeError``."""
    if _STATE.enabled:
        replace(wanted)
        return
    project = project_session.current()
    if project is None:
        raise RuntimeError("no hay un proyecto abierto: no hay destinos que previsualizar")
    _quit_the_others()
    _STATE.failed = False
    _STATE.enabled = True
    _STATE.ask = wanted
    _STATE.framed = False
    _STATE.target = _view_target()
    try:
        space = bpy.types.SpaceView3D
        _STATE.handles = [space.draw_handler_add(_draw_view, (), "WINDOW", "POST_VIEW"), space.draw_handler_add(_draw_pixels, (), "WINDOW", "POST_PIXEL")]
        _listen()
        rebuild(project)
    except BaseException:
        disable()
        raise


def _view_target() -> Any:
    """La Vista 3D donde se activa la vista previa (la de la orden o la última usada de la ventana: ``bl.ui.views.target_view3d``), o ``None`` si no hay (un guion, ``blender -b``)."""
    try:
        from ..ui import views as ui_views  # al usarlo: bl.ui importa bl.draw

        return ui_views.target_view3d(bpy.context)
    except (ReferenceError, AttributeError, RuntimeError):
        return None


def replace(wanted: DumpAsk) -> None:
    """Cambia lo que se previsualiza por ``wanted`` y lo rehace (la orden lo llama al calcular o al cambiar los campos de su diálogo); lo de antes se sigue dibujando hasta que acabe. Sin la vista previa
    activa, nada."""
    if not _STATE.enabled:
        return
    _STATE.ask = wanted
    rebuild()


def disable() -> None:
    """Quita la vista previa: los manejadores de dibujo, los lotes, lo que se construía, lo que la quitaba y su resumen. Ya quitada, nada."""
    was = _STATE.enabled
    _STATE.enabled = False
    _close_steps()
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    handles, _STATE.handles = _STATE.handles, []
    for handle in handles:
        bpy.types.SpaceView3D.draw_handler_remove(handle, "WINDOW")
    while _STATE.undo:
        try:
            _STATE.undo.pop()()
        except Exception:  # noqa: BLE001 - se sigue quitando lo demás
            LOGGER.debug("No se pudo quitar una escucha de la vista previa de los destinos", exc_info=True)
    _STATE.built = None
    _STATE.request = None
    _STATE.ask = None
    _STATE.preview = None
    restore, _STATE.restore = _STATE.restore, None
    _STATE.target, _STATE.framed = None, False
    if was:
        _restore_view(restore)
        design_draw.redraw()


def register() -> None:
    """Nada que poner: los manejadores solo están mientras la vista previa está activa."""
    _STATE.failed = False


def unregister() -> None:
    """Quita la vista previa si está activa (principio 8)."""
    disable()
