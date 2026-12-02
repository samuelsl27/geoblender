# SPDX-License-Identifier: GPL-3.0-or-later
"""La vista previa del plan (fases y avances) en la Vista 3D (spec 022, T38; HU-022-4; RF-022-18, RF-022-19, RF-022-29; RNF-022; plan 022 §5.5; UI-11, UI-12, UI-16, UI-17, UI-31; comprobación manual en la T50).

Con ella activa (la pide el botón «Vista previa» de «Definir fases…», «Comprobar fases…», «Reparar fases…» y «Avances por periodo…»), la Vista 3D enseña, encima de la escena y **sin escribir nada en el
proyecto ni crear objetos** (como la vista previa de una corta, ``bl.draw.pit``, de la que sigue el patrón y reutiliza los lotes, la leyenda y el resumen: :class:`bl.draw.design.Built`):

- **de las fases** (:class:`PlanAsk` con ``phases``): el contorno del **recinto** (:data:`ENCLOSURE`) y **cada marca** (:func:`mark_key`) con el color de su orden de prioridad, su nombre y su orden; y,
  tras «Calcular», **cada fase resultante** (:func:`phase_key`: el color de su marca, su nombre y su área) y **cada hallazgo en su lugar** (:data:`FINDING`);
- **de los avances** (``advances``): **la línea o el punto de arranque** de cada frente (:data:`START`), **la flecha del azimut de avance** (:data:`ARROW`; **con su explicación**: hacia donde avanza la
  excavación, medido desde el norte y en sentido horario; un frente por distancia no la tiene), **el contorno de cada dominio** (:data:`DOMAIN`) y, tras «Calcular», **el contorno de cada avance** por
  frente y periodo (:func:`contour_key`: **un color por periodo, el mismo que el de los objetos ADVANCE de la escena (``phase_views.color_of``; el de QGIS es otro: T37, decisión 2)**, y su rótulo con el frente, el periodo y su fecha de fin: el color nunca es la única
  señal, UI-31) y los hallazgos en su lugar; un cálculo rechazado es su causa en el resumen y no un dibujo.

**La vista se encuadra una vez** (T62, M-2; UI-12): con la vista previa abierta desde un diálogo modal la persona no puede acercar la vista y, con el recinto lejos de lo que miraba, no veía nada de lo previsto.
Al acabar de construirse por primera vez (:func:`_frame_once`), la Vista 3D desde la que se activó se **encuadra en la caja de lo que dibuja** (``plan_preview.extent``, con ``bl.ui.views.frame_box``); rehacerla
al cambiar un campo no vuelve a encuadrar, y al quitarla (:func:`disable`) la vista **vuelve a como estaba** —salvo que la persona la haya movido entretanto: su gesto no se deshace—.

**La leyenda va anclada a una esquina** y **no tapa la vista** (UI-12): abajo a la derecha, y si tiene más filas de las que caben por debajo del centro de la región (:func:`fit_legend`), se corta con una
fila «… y N más»; el resumen, arriba a la izquierda y también por debajo del centro (``bl.draw.design.summary_items``). No impide orbitar, hacer zoom ni seleccionar: son manejadores de dibujo sin ninguna
ventana ni modal propios.

Aquí **no se calcula nada de minería**: lo dice ``reserves.plan_preview`` (que solo lee lo preparado y calculado) y este módulo lo dibuja. Lo que se dibuja se construye sin ``gpu`` y se prueba en sus lotes
(``docs/trampas.md`` §3: sin GPU en ``blender -b``), **por pasos** de :data:`STEP_BUDGET_S` s con el temporizador (:func:`tick`; RF-022-29). Se **quita** (:func:`disable`) al pulsar su control otra vez,
**al cancelar** la orden, al cerrarla o crearla, **al cambiar de proyecto o de versión**, **al conmutar a la interfaz de Blender** (``bl.ui.switcher.add_blender_hook``) y al desactivar Geoblender
(:func:`unregister`, principio 8): ninguna sobrevive a eso (UI-11). Un error al dibujar se registra una vez y deja de dibujar: nunca una traza por fotograma. Las posiciones son locales respecto al GeoOrigin
(float64 hasta el último paso, ADR-0005). **No se importa al habilitar la extensión**: la importa la orden que la activa y :func:`bl.draw.unregister` la quita si está importada.
"""

from __future__ import annotations

import dataclasses
import logging
import sys
import time
from collections.abc import Callable, Generator, Sequence
from dataclasses import dataclass
from typing import Any

import blf
import bpy
import gpu
import numpy as np

from ...core.georef import world_to_local
from ...core.i18n import format_number, language, tr
from ...reserves import plan_labels, plan_preview
from ..scene import phase_views, project_session
from ..scene import versions as scene_versions
from . import constraints, design as design_draw, dh_overlay, entity
from .constraints import Batch, Label
from .dh_overlay import LegendRow

__all__ = [
    "ARROW", "ARROW_COLOR", "DOMAIN", "DOMAIN_COLOR", "ENCLOSURE", "ENCLOSURE_COLOR", "FINDING", "FINDING_COLOR", "PlanAsk", "Request", "START", "START_COLOR", "build_steps", "building", "built",
    "ask", "contour_key", "disable", "drawing", "enable", "enabled", "fit_legend", "mark_key", "on_project_changed", "on_version_changed", "phase_key", "preview", "rebuild", "register", "replace", "tick",
    "unregister",
]

LOGGER = logging.getLogger("geoblender.bl.draw")

ENCLOSURE = "plan_enclosure"
START = "plan_start"
ARROW = "plan_arrow"
DOMAIN = "plan_domain"
FINDING = "plan_finding"
"""Las claves (con el papel ``constraints.OUTLINE``) de los lotes de la vista previa del plan: el recinto, el arranque de cada frente, la flecha del azimut, el dominio y los hallazgos. Las marcas, las
fases y los contornos llevan una clave por color: :func:`mark_key`, :func:`phase_key` y :func:`contour_key`."""

STEP_BUDGET_S = constraints.STEP_BUDGET_S
"""Lo que dura como mucho cada paso de la construcción (ninguna llamada de más de 0,05 s: el de ``constraints`` es de 15 ms)."""
TICK_BUDGET_S = constraints.TICK_BUDGET_S
TICK_INTERVAL_S = constraints.TICK_INTERVAL_S
"""Lo que avanza como mucho cada llamada del temporizador y la espera entre dos."""

ENCLOSURE_COLOR: constraints.Color = (1.0, 1.0, 1.0, 1.0)
START_COLOR: constraints.Color = (0.20, 0.95, 0.45, 1.0)
ARROW_COLOR: constraints.Color = (1.0, 1.0, 1.0, 1.0)
DOMAIN_COLOR: constraints.Color = (0.75, 0.75, 0.80, 1.0)
FINDING_COLOR: constraints.Color = (0.95, 0.20, 0.20, 1.0)
ENCLOSURE_PX = 2.5
MARK_PX = 1.5
PHASE_PX = 2.5
CONTOUR_PX = 2.5
DOMAIN_PX = 1.5
START_PX = 3.5
ARROW_PX = 2.5
FINDING_PX = 3.0
ARROW_RANK = 0
DOMAIN_RANK = 0
MARK_RANK = 0
PHASE_RANK = 1
CONTOUR_RANK = 1
START_RANK = 2
FINDING_RANK = 3
"""El rango de los nombres (el que se salta si cae sobre otro: ``design.label_layout``): primero los hallazgos y el arranque, luego los contornos y las fases y, al final, las flechas, los dominios y las
marcas."""
COLORS = len(phase_views.PALETTE)
"""Los colores por orden (el de las fases y los periodos de la escena): con más elementos que colores vuelve al primero."""


def mark_key(rank: int) -> str:
    """La clave del lote de las marcas de orden ``rank`` (su color es el del orden, módulo el largo de la paleta)."""
    return f"plan_mark_{int(rank) % COLORS}"


def phase_key(rank: int) -> str:
    """La clave del lote de las fases de orden ``rank``."""
    return f"plan_phase_{int(rank) % COLORS}"


def contour_key(rank: int) -> str:
    """La clave del lote de los contornos de los periodos de orden ``rank``."""
    return f"plan_contour_{int(rank) % COLORS}"


def _ranked_color(key: str) -> constraints.Color:
    return phase_views.color_of(int(key.rsplit("_", 1)[1]))


# --- Los datos de lo que se prepara ----------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class PlanAsk:
    """Lo que se previsualiza: **las fases** que se preparan (``phases``: la :class:`~reserves.phases_store.PreparedPhases` de «Definir fases…», «Comprobar fases…» o «Reparar fases…») o **los avances**
    de un plan (``advances``: la :class:`~reserves.advance_store.PreparedAdvances` de «Avances por periodo…»), y, si ya se calculó, ``calculation`` (la ``PhasesCalculation`` o la
    ``AdvanceCalculation``). Una sola de las dos cosas. ``name``: el nombre que la persona escribió para la partición (T57: la leyenda y el resumen lo dicen, no su código)."""

    phases: Any = None
    advances: Any = None
    calculation: Any = None
    name: str = ""

    def __post_init__(self) -> None:
        if (self.phases is None) == (self.advances is None):
            raise ValueError("la vista previa del plan es de una sola cosa: las fases que se preparan o los avances de un plan, no de dos ni de ninguna")

    @property
    def kind(self) -> str:
        """Qué se previsualiza: ``"phases"`` o ``"advances"``."""
        return "advances" if self.advances is not None else "phases"

    @property
    def source(self) -> Any:
        """Lo preparado."""
        return self.advances if self.advances is not None else self.phases

    @property
    def version_uid(self) -> str | None:
        """La versión sobre la que se prepara (``None`` si no tiene)."""
        version = getattr(self.source, "version", None)
        return None if version is None else str(version.uid)

    @property
    def version_code(self) -> str:
        """Su código (``""`` si no tiene versión)."""
        version = getattr(self.source, "version", None)
        return "" if version is None else str(version.code)

    @property
    def surface(self) -> str:
        """La superficie sobre la que se dibuja: la de partida de los avances; sin ella (las fases), la rejilla más reciente del proyecto."""
        return str(getattr(self.source, "surfaces", {}).get("start", "")) if self.advances is not None else ""

    @property
    def cell_m(self) -> float:
        """El lado de la celda de lo preparado (m): para el brazo de las cruces y la punta de las flechas."""
        grid = getattr(getattr(self.source, "job", None), "grid", None)
        if grid is not None and hasattr(grid, "dx"):
            return float(max(grid.dx, grid.dy))
        step = getattr(self.source, "step_m", None)
        return float(step) if isinstance(step, (int, float)) else 1.0


@dataclass(frozen=True, eq=False)
class Request:
    """Lo que se construye: el proyecto, la versión (``None``: ninguna) y su código, lo que se previsualiza, el idioma de los textos y el sello de lo que se lee."""

    project: Any
    version_uid: str | None
    version_code: str
    ask: PlanAsk
    language: str
    stamp: tuple[Any, ...]


# --- Funciones puras (sin gpu) ---------------------------------------------------------------------


def fit_legend(rows: Sequence[LegendRow], size: tuple[float, float], scale: float) -> Sequence[LegendRow]:
    """Las filas de la leyenda que caben **por debajo del centro** de una región de ``size`` px con la escala ``scale`` (UI-12: la leyenda va anclada a la esquina de abajo y no tapa la vista): las
    mismas ``rows`` si caben; si no, las primeras (el título entre ellas) y una última fila «… y N más». Con tan poco sitio que no cabrían dos, deja dos."""
    row, margin, pad = dh_overlay.ROW_PX * scale, dh_overlay.MARGIN_PX * scale, dh_overlay.PAD_PX * scale
    room = int((size[1] / 2.0 - margin - pad) // row)
    if len(rows) <= room:
        return rows
    keep = max(room, 2) - 1
    return (*rows[:keep], LegendRow(tr("… and {count} more rows", count=len(rows) - keep)))


def _date(value: Any) -> str:
    return str(value.isoformat())


def _g(value: float) -> str:
    """Un número al decimal, sin él si es entero, con el formato del idioma activo."""
    return format_number(value, 0 if float(value).is_integer() else 1)


def _start_segments(front: Any) -> np.ndarray:
    """El arranque de un frente: una línea (sus tramos) o un punto (una cruz)."""
    if front.start_is_point:
        return entity.cross_segments([(float(front.start[0, 0]), float(front.start[0, 1]))], 1.0)
    return entity._axis_segments(front.start)


def _arrow_segments(front: Any, cell_m: float) -> np.ndarray:
    """La flecha de un frente por azimut: el asta (del medio del arranque a la punta) y las dos rayas de la punta."""
    axis = [front.arrow_from, front.arrow_tip]
    return np.concatenate([entity._axis_segments(axis), entity.arrow_segments(axis, entity._head_m(front.arrow_length_m, cell_m))])


def _hex(color: constraints.Color) -> str:
    return entity._hex(color)


# --- Construir -------------------------------------------------------------------------------------


def _without_version(request: Request) -> tuple[design_draw.Built, None]:
    """Lo que dibuja la vista previa del plan sin versión activa: nada, y lo dice."""
    lines = constraints.Built(request.version_uid, request.version_code, "", "", (), (), (LegendRow(tr("Preview of the plan")), LegendRow(tr("No active version: nothing to preview"))), request.stamp)
    notice = tr("There is no active version: the preview of the plan needs one")
    return design_draw.Built(lines, None, (), ((notice, True),)), None


def _readable(ground: Any) -> Any:
    """``ground`` con el nombre de su superficie como lo escribió la persona («Partida»), no el estable de su dato (``gis_dtm_partida``): la leyenda de la vista previa de las fases y los avances no enseña
    una clave interna (UI-08; spec 022, T57, H3-1). Sin superficie, ``None``; las demás vistas previas (``bl.draw.constraints.surface_rows``) siguen como estaban."""
    if ground is None:
        return None
    from ...core.views.card import readable_name  # al dibujar: no al habilitar

    return dataclasses.replace(ground, name=readable_name(ground.name), asked=readable_name(ground.asked) if ground.asked else "")


def _advances_legend(request: Request, found: Any, ground: Any, drawn: set[str]) -> tuple[LegendRow, ...]:
    version = request.version_code or tr("No version")
    rows = [LegendRow(tr("Preview of «{name}» · {version}", name=found.plan_name, version=version))]
    if START in drawn:
        rows.append(LegendRow(tr("Start point of each front") if all(front.start_is_point for front in found.fronts) else tr("Start line of each front"), _hex(START_COLOR)))
    if ARROW in drawn:
        rows.append(LegendRow(tr("Arrow: towards where the excavation advances (azimuth from the north, clockwise)"), _hex(ARROW_COLOR)))
    if DOMAIN in drawn:
        rows.append(LegendRow(tr("Domain of each front"), _hex(DOMAIN_COLOR)))
    for item in found.periods:
        rows.append(LegendRow(tr("«{period}» · until {date}", period=item.name, date=_date(item.end_date)), _hex(phase_views.color_of(item.rank))))
    if FINDING in drawn:
        rows.append(LegendRow(tr("Findings ({count})", count=len(found.findings)), _hex(FINDING_COLOR)))
    rows.extend(constraints.surface_rows(_readable(ground)))
    return tuple(rows)


def _advances_summary(request: Request, found: Any) -> tuple[tuple[str, bool], ...]:
    version = request.version_code or tr("No version")
    if not found.calculated:
        return ((tr("Preview of «{name}» in {version}: {fronts} fronts with their start, the arrow of their advance and their domain. Nothing is written until «Create advances».",
                    name=found.plan_name, version=version, fronts=len(found.fronts)), False),)
    lines: list[tuple[str, bool]] = []
    if found.reason:
        lines.append((tr("Preview of «{name}» in {version}, as left by «Calculate»: it cannot be created.", name=found.plan_name, version=version), True))
        lines.append((found.reason, True))
    else:
        lines.append((tr("Preview of «{name}» in {version}, as left by «Calculate»: {contours} contours of {periods} periods in {fronts} fronts. Nothing is written until «Create advances».",
                         name=found.plan_name, version=version, contours=len(found.contours), periods=len(found.periods), fronts=len(found.fronts)), False))
    if found.findings:
        lines.append((tr("{count} findings, each one in its place if it has one", count=len(found.findings)), True))
    return tuple(lines)


def _build_advances(request: Request, budget_s: float) -> Generator[None, None, tuple[design_draw.Built, Any]]:
    ask, project = request.ask, request.project
    origin = project.origin
    found = yield from plan_preview.advances_preview_steps(ask.source, ask.calculation, request.language)
    ground = yield from constraints.ground_steps(project, ask.surface, request.version_uid, budget_s=budget_s)
    cell = ask.cell_m
    arm = max(constraints.POINT_ARM_M, entity.POINT_ARM_CELLS * cell)
    two_d: dict[str, tuple[constraints.Color, float, list[np.ndarray]]] = {
        DOMAIN: (DOMAIN_COLOR, DOMAIN_PX, [design_draw.ring_segments([ring for front in found.fronts for ring in front.domain])]),
        START: (START_COLOR, START_PX, [_start_segments(front) for front in found.fronts]),
        ARROW: (ARROW_COLOR, ARROW_PX, [_arrow_segments(front, cell) for front in found.fronts if front.arrow_tip is not None]),
        FINDING: (FINDING_COLOR, FINDING_PX, [entity.cross_segments([item.place for item in found.findings if item.place is not None], arm)])}
    by_period: dict[int, list[np.ndarray]] = {}
    for item in found.contours:
        by_period.setdefault(item.rank, []).append(design_draw.ring_segments(item.rings))
    contour_keys: dict[str, list[np.ndarray]] = {}
    for rank in sorted(by_period):
        contour_keys.setdefault(contour_key(rank), []).extend(by_period[rank])
    order = [DOMAIN, *contour_keys, START, ARROW, FINDING]
    batches: list[Batch] = []
    drawn: set[str] = set()
    for key in dict.fromkeys(order):
        if key in contour_keys:
            color, width, parts = _ranked_color(key), CONTOUR_PX, contour_keys[key]
        else:
            color, width, parts = two_d[key]
        batch = yield from entity._drape(parts, key, color, width, ground, origin, budget_s)
        if batch is not None:
            batches.append(batch)
            drawn.add(key)
    named: list[tuple[str, tuple[float, float], constraints.Color, int, str]] = []
    for front in found.fronts:
        if front.arrow_tip is not None and front.azimuth_deg is not None:
            tip = front.arrow_tip
            named.append((tr("«{front}»: the excavation advances towards {azimuth}° (measured from the north, clockwise)", front=front.name, azimuth=_g(front.azimuth_deg)), tip, ARROW_COLOR,
                          ARROW_RANK, "right" if tip[0] < float(front.arrow_from[0]) - 1e-9 else "left"))  # type: ignore[index]
        place = (float(front.start[0, 0]), float(front.start[0, 1]))
        if front.mode == "distance":
            named.append((tr("Start of «{front}»: the advance is measured as a distance along the enclosure from here", front=front.name), place, START_COLOR, START_RANK, "left"))
        else:
            named.append((tr("Start of «{front}»", front=front.name), place, START_COLOR, START_RANK, "left"))
        if front.anchor is not None and front.domain:
            named.append((tr("Domain of «{front}»: {phases}", front=front.name, phases=", ".join(front.phases)), front.anchor, DOMAIN_COLOR, DOMAIN_RANK, "left"))
    for item in found.contours:
        text = tr("«{front}» · «{period}» · until {date}", front=item.front_name, period=item.period_name, date=_date(item.end_date))
        if item.fixed:
            text = tr("{text} · fixed by hand", text=text)
        named.append((text, item.anchor, phase_views.color_of(item.rank), CONTOUR_RANK, "left"))
    for item in found.findings:
        if item.place is not None:
            named.append((plan_labels.bounded(item.text), item.place, FINDING_COLOR, FINDING_RANK, "left"))  # corto: el detalle, en la ventana de hallazgos (T60, H3-4)
    labels = yield from _label_steps(named, ground, origin, budget_s)
    lines = constraints.Built(request.version_uid, request.version_code, "", "" if ground is None else ground.name, tuple(batches), tuple(labels),
                              _advances_legend(request, found, ground, drawn), request.stamp)
    return design_draw.Built(lines, None, (), _advances_summary(request, found)), found


def _label_steps(named: Sequence[tuple[str, tuple[float, float], constraints.Color, int, str]], ground: Any, origin: Any, budget_s: float) -> Generator[None, None, list[Label]]:
    """Los nombres con su sitio sobre ``ground`` (a la cota del GeoOrigin sin ella)."""
    if not named:
        return []
    places = np.array([place for _text, place, _color, _rank, _align in named], dtype=np.float64).reshape(-1, 2)
    spots = yield from constraints.drape_points_steps(places, ground, origin, budget_s=budget_s)
    return [Label(text, (float(x), float(y), float(z)), color, rank, align) for (text, _place, color, rank, align), (x, y, z) in zip(named, spots.tolist(), strict=True)]


def _phases_legend(request: Request, found: Any, ground: Any, drawn: set[str]) -> tuple[LegendRow, ...]:
    version = request.version_code or tr("No version")
    rows = [LegendRow(tr("Preview of «{name}» · {version}", name=found.shown, version=version))]
    if ENCLOSURE in drawn:
        rows.append(LegendRow(tr("Enclosure of the phases ({area} m²)", area=format_number(found.enclosure_area_m2 or 0.0, 0)), _hex(ENCLOSURE_COLOR)))
    marks = sorted(key for key in drawn if key.startswith("plan_mark_"))
    if marks:
        rows.append(LegendRow(tr("Marks ({count}): one colour each, by order of priority; the colours repeat", count=len(found.marks)), _hex(_ranked_color(marks[0]))))
    shown = sorted(key for key in drawn if key.startswith("plan_phase_"))
    if shown:
        rows.append(LegendRow(tr("Phases ({count}): the colour of their mark", count=len(found.phases)), _hex(_ranked_color(shown[0]))))
    if FINDING in drawn:
        rows.append(LegendRow(tr("Findings ({count})", count=len(found.findings)), _hex(FINDING_COLOR)))
    rows.extend(constraints.surface_rows(_readable(ground)))
    return tuple(rows)


def _phases_summary(request: Request, found: Any) -> tuple[tuple[str, bool], ...]:
    version = request.version_code or tr("No version")
    blocking = any(item.severity == "error" for item in found.findings)
    if not found.calculated:
        return ((tr("Preview of the phases «{name}» in {version}: the enclosure and {marks} marks. Nothing is written until «Create phases».", name=found.shown, version=version,
                    marks=len(found.marks)), False),)
    lines: list[tuple[str, bool]] = []
    if found.mode == "check":
        lines.append((tr("Preview of the check in {version}: {count} findings.", version=version, count=len(found.findings)), False))
        return tuple(lines)
    if found.phases:
        lines.append((tr("Preview of the phases «{name}» in {version}, as left by «Calculate»: {phases} phases in an enclosure of {area} m². Nothing is written until «Create phases».",
                         name=found.shown, version=version, phases=len(found.phases), area=format_number(found.enclosure_area_m2 or 0.0, 0)), False))
    else:
        lines.append((tr("Preview of the phases «{name}» in {version}, as left by «Calculate»: the partition cannot be created.", name=found.shown, version=version), True))
    if found.findings:
        lines.append((tr("{count} findings, each one in its place if it has one", count=len(found.findings)), blocking or not found.phases))
    return tuple(lines)


def _shape_segments(shape: Any, arm: float) -> list[np.ndarray]:
    """Los tramos de una marca o una fase: sus anillos, sus caminos o una cruz por punto."""
    if shape.kind == "polygon":
        return [design_draw.ring_segments(shape.parts)]
    if shape.kind == "line":
        return [entity._axis_segments(part) for part in shape.parts if len(part) > 1]
    return [entity.cross_segments([(float(point[0]), float(point[1])) for part in shape.parts for point in part], arm)]


def _build_phases(request: Request, budget_s: float) -> Generator[None, None, tuple[design_draw.Built, Any]]:
    ask, project = request.ask, request.project
    origin = project.origin
    found = plan_preview.phases_preview(ask.source, ask.calculation, request.language, ask.name)
    yield
    ground = yield from constraints.ground_steps(project, ask.surface, request.version_uid, budget_s=budget_s)
    arm = max(constraints.POINT_ARM_M, entity.POINT_ARM_CELLS * ask.cell_m)
    pieces: dict[str, tuple[constraints.Color, float, list[np.ndarray]]] = {
        ENCLOSURE: (ENCLOSURE_COLOR, ENCLOSURE_PX, [design_draw.ring_segments(found.enclosure)]),
        FINDING: (FINDING_COLOR, FINDING_PX, [entity.cross_segments([item.place for item in found.findings if item.place is not None], arm)])}
    for shapes, key_of, width in ((found.marks, mark_key, MARK_PX), (found.phases, phase_key, PHASE_PX)):
        for shape in sorted(shapes, key=lambda item: item.rank):
            key = key_of(shape.rank)
            pieces.setdefault(key, (_ranked_color(key), width, []))[2].extend(_shape_segments(shape, arm))
    order = [ENCLOSURE, *sorted(key for key in pieces if key.startswith("plan_mark_")), *sorted(key for key in pieces if key.startswith("plan_phase_")), FINDING]
    batches: list[Batch] = []
    drawn: set[str] = set()
    for key in order:
        color, width, parts = pieces[key]
        batch = yield from entity._drape(parts, key, color, width, ground, origin, budget_s)
        if batch is not None:
            batches.append(batch)
            drawn.add(key)
    named: list[tuple[str, tuple[float, float], constraints.Color, int, str]] = []
    for shape in found.marks:
        if shape.parts:
            first = np.asarray(shape.parts[0])
            named.append((_mark_text(shape), (float(first[0, 0]), float(first[0, 1])), phase_views.color_of(shape.rank), MARK_RANK, "left"))
    for shape in found.phases:
        if shape.parts:
            named.append((tr("«{name}» · {area} m²", name=shape.name, area=format_number(shape.area_m2 or 0.0, 0)), _inside(shape.parts), phase_views.color_of(shape.rank), PHASE_RANK, "left"))
    for item in found.findings:
        if item.place is not None:
            named.append((plan_labels.bounded(item.text), item.place, FINDING_COLOR, FINDING_RANK, "left"))
    labels = yield from _label_steps(named, ground, origin, budget_s)
    lines = constraints.Built(request.version_uid, request.version_code, "", "" if ground is None else ground.name, tuple(batches), tuple(labels),
                              _phases_legend(request, found, ground, drawn), request.stamp)
    return design_draw.Built(lines, None, (), _phases_summary(request, found)), found


def _inside(rings: Sequence[Any]) -> tuple[float, float]:
    """Un punto de **dentro** de lo que cercan ``rings`` (la fase y sus huecos: ``plan_labels.interior_point``), no la media de sus vértices, que en una fase en «U» o con un hueco cae fuera de ella
    (T60, H3-4); sin superficie, su primer vértice."""
    try:
        return plan_labels.interior_point(rings)
    except ValueError:
        first = np.asarray(rings[0], dtype=np.float64)
        return (float(first[0, 0]), float(first[0, 1]))


def _mark_text(shape: Any) -> str:
    text = tr("«{name}» · order {order}", name=shape.name, order=shape.priority)
    return tr("{text} · is the rest", text=text) if shape.rest else text


def _build(request: Request, budget_s: float) -> Generator[None, None, tuple[design_draw.Built, Any]]:
    """Los pasos que construyen lo que dibuja la vista previa para ``request`` según lo que se previsualiza (:attr:`PlanAsk.kind`). El resultado es el ``StopIteration.value``: lo que se dibuja (un
    :class:`bl.draw.design.Built`) y lo que da ``reserves.plan_preview`` (``None`` sin versión activa)."""
    if request.version_uid is None:
        return _without_version(request)
    if request.ask.kind == "advances":
        return (yield from _build_advances(request, budget_s))
    return (yield from _build_phases(request, budget_s))


def build_steps(request: Request, *, budget_s: float = STEP_BUDGET_S) -> Generator[None, None, design_draw.Built]:
    """:func:`_build` sin lo que dio ``reserves.plan_preview``: el resultado es solo lo que se dibuja (un :class:`bl.draw.design.Built`)."""
    built_view, _found = yield from _build(request, budget_s)
    return built_view


# --- Activar y quitar ------------------------------------------------------------------------------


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


def _frame_once(found: Any) -> None:
    """Encuadra, **una vez por activación**, la Vista 3D de destino en la caja de lo que dibuja la vista previa (``plan_preview.extent``, en locales; T62, M-2) y anota cómo estaba para devolverla
    (:func:`_restore_view`). Sin Vista 3D (un guion, ``blender -b``), sin nada que dibujar o con una vista que ya no existe, no hace nada ni falla."""
    if _STATE.framed:
        return
    _STATE.framed = True
    target, request = _STATE.target, _STATE.request
    box = None if found is None else plan_preview.extent(found)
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
        LOGGER.debug("No se pudo encuadrar la vista en la vista previa del plan", exc_info=True)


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
        self.steps: Generator[None, None, tuple[design_draw.Built, Any]] | None = None
        self.request: Request | None = None
        self.ask: PlanAsk | None = None
        self.preview: Any = None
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


def ask() -> PlanAsk | None:
    """Lo que se previsualiza ahora; ``None`` si no está activa."""
    return _STATE.ask


def preview() -> Any:
    """Lo último que dio ``reserves.plan_preview`` (``AdvancesPreview`` o ``PhasesPreview``); ``None`` si no hay."""
    return _STATE.preview


def _fail(what: str) -> None:
    _STATE.failed = True
    LOGGER.exception("No se pueden dibujar %s de la vista previa del plan: se apaga", what)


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
        shown = _STATE.built
        legend = fit_legend(shown.lines.legend, size, scale)
        if legend is not shown.lines.legend:
            shown = dataclasses.replace(shown, lines=dataclasses.replace(shown.lines, legend=tuple(legend)))
        items = design_draw.screen_items(shown, np.array(rv3d.perspective_matrix), size, measure=design_draw.measure, scale=scale, covered_px=covered)
        if items:
            dh_overlay.paint(items, size, scale=scale)
    except Exception:  # una traza por fotograma no ayuda a nadie
        _fail("el resumen y la leyenda")


def _close_steps() -> None:
    steps, _STATE.steps = _STATE.steps, None
    if steps is not None:
        steps.close()


def rebuild(project: Any = None) -> None:
    """Empieza a construir de nuevo lo que dibuja la vista previa para lo que se previsualiza (:func:`ask`) en el proyecto de la sesión (o ``project``), y deja un temporizador que da los pasos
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
        LOGGER.warning("No se pudo preparar la vista previa del plan", exc_info=True)
        project_session.notify(tr("The preview of the plan could not be prepared: {detail}", detail=design_draw.error_text(exc)))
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


def enable(wanted: PlanAsk) -> None:
    """Activa la vista previa de ``wanted`` (las fases o los avances que se preparan): quita las vistas previas de diseño y de una entidad si estaban (comparten el resumen de la vista), pone los
    manejadores de dibujo, apunta lo que la quita y empieza a construirla (:func:`rebuild`). Ya activa, la cambia por ``wanted`` (:func:`replace`). Sin proyecto abierto, ``RuntimeError``."""
    if _STATE.enabled:
        replace(wanted)
        return
    project = project_session.current()
    if project is None:
        raise RuntimeError("no hay un proyecto abierto: no hay plan que previsualizar")
    design_draw.disable()  # comparten el resumen de la vista: solo una a la vez
    entity.disable()
    dumps = sys.modules.get(f"{__package__}.dump")  # y la de los destinos del estéril (spec 031, T29)
    if dumps is not None:
        dumps.disable()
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


def replace(wanted: PlanAsk) -> None:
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
            LOGGER.debug("No se pudo quitar una escucha de la vista previa del plan", exc_info=True)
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
