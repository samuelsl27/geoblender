# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que enseñan los diálogos de las fases y los avances (spec 022, T40; HU-022-1; RF-022-01 a RF-022-05, RF-022-29; plan 022 §5.3.3 y §5.5; UI-01, UI-02, UI-03, UI-07, UI-09, UI-11, UI-12).

Las órdenes (``bl.ops.res_plan``) no calculan ni arman textos de resultado: el **resumen** de lo que dejó «Calcular» (el número de fases, el área y el perímetro de **la geometría** de cada una, lo que
ganan o pierden al simplificar o reparar, los vértices y los hallazgos con su lugar) se arma aquí con las cifras de ``reserves.phases_store`` y el formato único de cada magnitud (UI-07: m² y m sin
decimales de más, ha con dos, coma decimal) y se dibuja en el diálogo de crear. **Nada se escribe** con esto (UI-18): el resumen vive en memoria y se vacía al cancelar, crear, cambiar de proyecto y
desactivar Geoblender (UI-11). Un diálogo cabe en 1920 × 1001 a las tres escalas (UI-01): el resumen del diálogo se recorta en :data:`MAX_PHASE_LINES` fases y :data:`MAX_FINDING_LINES` hallazgos y dice
cuántos más hay; el informe de la orden lleva todo.

**La tabla de los vértices** (T41; RF-022-07, D-10): :func:`vertices_summary` arma, de lo que **está guardado** de una partición (``reserves.phases_layer``: la tabla de fases y la de vértices, sin
recalcular nada), lo que enseña el diálogo de «Vértices replanteables de las fases…»: cada fase con su área, su perímetro y sus vértices y los primeros vértices numerados con X e Y, al formato único de
cada magnitud (UI-07) y a los decimales pedidos; el CSV lleva la tabla entera. Se dibuja con :func:`draw_lines`.

**El panel «Plan de avances»** (T42; HU-022-2; RF-022-08, 10, 15, 28; UI-01 a UI-04, UI-07, UI-21, UI-28, UI-29): ``GEOBLENDER_PT_res_plan`` (la barra N, pestaña «Planificación», y su ventana con
``wm.call_panel``) enseña **los planes del proyecto** y, del elegido, **tres listas** —periodos, frentes, rellenos y escombreras—, cada una con «Añadir», «Editar…» y «Quitar» (un diálogo corto por
fila, ``bl.ops.res_plan_edit``) y la caja «Producción y restauración» con el **tipo de cada cifra** (ADOPTADO, HIPÓTESIS y «sin confirmar»; lo avanzado, plegado). **T59 (H3-2, UI-01): las tres listas y las cifras son cuatro secciones plegables y solo hay una abierta** (:data:`SECTIONS`, :func:`section_opened`), para que la ventana quepa
bajo las barras a 1,0, 1,25 y 1,5556. El panel **no calcula ni lee el proyecto
al dibujar** (como la ventana de la cubicación): :func:`refresh_plan` lee lo guardado (``reserves.plan_store``, los parámetros de la versión activa y las listas de capas, perfiles, superficies y fases) y
lo deja en ``WindowManager.geoblender_res_panels``; dibujar solo lo muestra. Cada dato se edita en **un solo sitio** (UI-29): el panel; los diálogos lo escriben con ``res.edit_plan``.

**El resumen de los avances** (T43; HU-022-2, HU-022-4; RF-022-12, 13, 20; UI-01, UI-07, UI-12, UI-14): :func:`advances_summary` arma, de lo que dejó «Calcular» en «Avances por periodo…» (una
``reserves.advance_run.AdvanceCalculation``; nada escrito), por periodo su fecha de fin, sus años y lo restaurado y, por frente, su posición, lo alcanzado de su objetivo y la diferencia (t o m³ y %), **los
avisos de capacidad con su déficit antes que los demás hallazgos**, la diferencia de los momentos y lo que escribiría «Crear avances» o **la causa de que no se pueda crear**; el del diálogo se recorta
(:data:`MAX_ADVANCE_LINES`, :data:`MAX_CAPACITY_LINES`, :data:`MAX_ADVANCE_FINDINGS`) y dice cuántos más hay; el informe de la orden lleva todo. :func:`set_pending` deja **el estado «a medias»** (calculado, sin
crear) que enseña el panel del plan con «Retomar el cálculo» y «Descartar el cálculo» (UI-14); :func:`clear` lo vacía con el resumen.

**Los hallazgos** (T44; HU-022-4; RF-022-18, 30; UI-09, UI-13): el resumen de un cálculo (:func:`draw_summary`) dibuja, **si hay hallazgos**, el botón «Mostrar los hallazgos…» de la ventana de ``bl.ui.plan_findings``
(con el cálculo abierto como origen) y el panel del plan, :func:`draw_findings_link`, el de los hallazgos guardados de los avances creados del plan elegido, con cuántos hay.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import bpy

from ...core.errors import GeoblenderError
from ...core.i18n import format_number, language, tr, translate
from ...core.params import PROJECT_SCOPE, VERSION_SCOPE, ParameterStore
from ...core.params import definition as param_definition
from ...core.params.store import shown_value
from ...reserves import params as res_params
from ...reserves import plan_state
from ...reserves import surfaces as res_surfaces
from ...reserves import plan_format
from ..props.res import WINDOW_MANAGER_PROPERTY
from ..scene import project_session
from ..scene import versions as scene_versions
from . import constraint_panels, core_panel, des_panels, labels, res_panels
from .card import SHOW_FINDINGS

if TYPE_CHECKING:
    from ...reserves.plan_model import Plan

LOGGER = logging.getLogger("geoblender.bl.ui")

__all__ = [
    "MAX_ADVANCE_FINDINGS",
    "MAX_ADVANCE_LINES",
    "MAX_CAPACITY_LINES",
    "MAX_DUMP_LINES",
    "MAX_FINDING_LINES",
    "MAX_PHASE_LINES",
    "MAX_VERTEX_LINES",
    "PLAN_PANEL",
    "SECTIONS",
    "SummaryLine",
    "advances_summary",
    "capacity_text",
    "choices",
    "clear",
    "default_figure_lines",
    "draw_findings_link",
    "draw_lines",
    "draw_plan",
    "draw_summary",
    "draw_text",
    "dump_lines",
    "forget_plan",
    "install",
    "label_of",
    "localize",
    "pending",
    "phases_summary",
    "plan_chosen",
    "plan_view",
    "quantity",
    "refresh_plan",
    "section_opened",
    "set_pending",
    "show",
    "shown",
    "surface_label",
    "uninstall",
    "vertices_summary",
]

MAX_PHASE_LINES = 5
"""Cuántas fases cuenta el resumen del diálogo (las demás, «… y N fases más»); el informe de la orden las lleva todas."""
MAX_FINDING_LINES = 4
"""Cuántos hallazgos cuenta el resumen del diálogo; los demás, «… y N hallazgos más»."""
MAX_VERTEX_LINES = 5
"""Cuántos vértices enseña la tabla del diálogo de los vértices (los demás, «… y N vértices más en el CSV»)."""
MAX_ADVANCE_LINES = 6
"""Cuántas líneas de periodo y de frente cuenta el resumen de los avances del diálogo (las demás, «… y N líneas más en el informe»): con ellas, la ventana de crear cabe en 1920 × 1001 a 1,5556 (UI-01)."""
MAX_CAPACITY_LINES = 1
"""Cuántos avisos de capacidad cuenta el resumen del diálogo: **el de mayor déficit** (el estéril esponjado es acumulado: el del último periodo contiene el de los anteriores); el informe los lleva todos."""
MAX_ADVANCE_FINDINGS = 1
"""Cuántos hallazgos de las comprobaciones cuenta el resumen de los avances del diálogo (cada uno ocupa varias líneas: UI-01); el informe los lleva todos."""
CAPACITY_CODES = ("res.advance_capacity_deficit", "res.advance_no_capacity")
"""Los avisos de capacidad (RF-022-20): salen antes de crear y no lo impiden."""
MAX_DUMP_LINES = 1
"""Cuántos avisos de los destinos de la 031 cuenta el resumen del diálogo (RF-031-16): **el primero**, el del periodo en que antes no cabe; el informe los lleva todos (UI-01)."""
_HECTARE_M2 = 10_000.0


@dataclass(frozen=True, slots=True)
class SummaryLine:
    """Una línea del resumen: su ``text`` y si es un aviso (``alert``: ámbar, con su icono)."""

    text: str
    alert: bool = False


@dataclass(eq=False)
class _Shown:
    title: str = ""
    lines: tuple[SummaryLine, ...] = ()
    findings: int = 0


_SHOWN = _Shown()


@dataclass(eq=False)
class _Pending:
    text: str = ""


_PENDING = _Pending()


def quantity(value: float, unit: str) -> str:
    """``value`` con el formato único de su magnitud (UI-07; T53): m² con dos decimales, m³ con uno, las hectáreas con dos y lo demás de ``reserves.table``; coma decimal en español."""
    return plan_format.quantity_text(value, unit)


def _more(count: int, kind: str) -> SummaryLine:
    return SummaryLine(tr("… and {count} more phases in the report", count=count) if kind == "phases" else tr("… and {count} more findings in the report", count=count))


def _phase_text(line: Any) -> str:
    text = tr("«{name}» · {area} ({ha}) · perimeter {perimeter} · {vertices} vertices", name=line.name, area=quantity(line.area_m2, "m2"), ha=quantity(line.area_m2 / _HECTARE_M2, "ha"),
              perimeter=quantity(line.perimeter_m, "m"), vertices=line.vertices)
    if line.gain_m2 is None or line.gain_pct is None:
        return text
    area, pct = quantity(abs(line.gain_m2), "m2"), quantity(abs(line.gain_pct), "%")
    return f"{text} · " + (tr("gains {area} ({pct})", area=area, pct=pct) if line.gain_m2 >= 0 else tr("loses {area} ({pct})", area=area, pct=pct))


def phases_summary(calculation: Any, *, version: str, layer: str, all_lines: bool = False) -> tuple[SummaryLine, ...]:
    """El resumen de ``calculation`` (una ``reserves.phases_store.PhasesCalculation``; nada escrito): en las reglas y en la reparación, el número de fases, el área del recinto y la suma, cada fase
    con su área, su perímetro, sus vértices y lo que gana o pierde, los hallazgos con su lugar y lo que escribiría «Crear fases» (o por qué no se puede); al comprobar, los hallazgos y que la capa
    no cambió. Con ``all_lines`` (el informe de la orden), sin recortar."""
    found = calculation.findings
    lines: list[SummaryLine] = []
    if calculation.prepared.mode == "check":
        phases = len(calculation.prepared.drawn)
        lines.append(SummaryLine(tr("{count} findings in {phases} phases of «{layer}»", count=len(found), phases=phases, layer=layer)))
    else:
        total = tr("{count} phases in an enclosure of {enclosure}: they add up to {total}", count=len(calculation.phases), enclosure=quantity(calculation.enclosure_area_m2, "m2"),
                   total=quantity(calculation.area_m2, "m2"))
        lines.append(SummaryLine(total))
        shown = calculation.phases if all_lines else calculation.phases[:MAX_PHASE_LINES]
        lines.extend(SummaryLine(_phase_text(line)) for line in shown)
        if len(shown) < len(calculation.phases):
            lines.append(_more(len(calculation.phases) - len(shown), "phases"))
    texts = found if all_lines else found[:MAX_FINDING_LINES]
    lines.extend(SummaryLine(item.text(language()), True) for item in texts)
    if len(texts) < len(found):
        lines.append(_more(len(found) - len(texts), "findings"))
    if calculation.prepared.mode == "check":
        lines.append(SummaryLine(tr("Nothing has been written or changed: the layer «{layer}» stays as it was", layer=layer)))
    elif calculation.creatable:
        lines.append(SummaryLine(tr("Nothing is written yet: «Create phases» writes {count} phases and their vertices in {version}", count=len(calculation.phases), version=version)))
    else:
        blocking = sum(1 for item in found if item.blocking)
        lines.append(SummaryLine(tr("The partition cannot be created: {count} findings must be fixed first; nothing has been written", count=blocking or len(found)), True))
    return tuple(lines)


def vertices_summary(name: str, version: str, phases: Sequence[Any], vertices: Sequence[Any], decimals: int) -> tuple[SummaryLine, ...]:
    """La tabla de los vértices de la partición ``name`` de ``version`` (T41; RF-022-07): de ``phases`` (``reserves.phases_layer.PhaseRecord``: el área y el perímetro **de la geometría guardada**) y
    de ``vertices`` (``VertexRecord``: el número global y X e Y absolutas), el total, cada fase con su área (m² y ha), su perímetro y sus vértices (hasta :data:`MAX_PHASE_LINES`), los primeros
    :data:`MAX_VERTEX_LINES` vértices con su número, su fase y X e Y a ``decimals`` decimales —un vértice común, el mismo número en cada fase que lo comparte— y lo que sigue en el CSV. Nada se escribe en
    el proyecto (UI-18): lo dice."""
    distinct = len({item.number for item in vertices})
    lines = [SummaryLine(tr("«{name}» in {version}: {phases} phases and {vertices} vertices (a vertex shared by several phases has one number)", name=name, version=version, phases=len(phases),
                            vertices=distinct))]
    for line in phases[:MAX_PHASE_LINES]:
        lines.append(SummaryLine(tr("«{name}» · {area} ({ha}) · perimeter {perimeter} · {vertices} vertices", name=line.phase, area=quantity(line.area_m2, "m2"),
                                    ha=quantity(line.area_m2 / _HECTARE_M2, "ha"), perimeter=quantity(line.perimeter_m, "m"), vertices=line.vertices)))
    if len(phases) > MAX_PHASE_LINES:
        lines.append(SummaryLine(tr("… and {count} more phases in the CSV", count=len(phases) - MAX_PHASE_LINES)))
    for item in vertices[:MAX_VERTEX_LINES]:
        lines.append(SummaryLine(tr("Vertex {number} · «{phase}» · X {x} · Y {y}", number=item.number, phase=item.phase, x=format_number(item.x, decimals), y=format_number(item.y, decimals))))
    if len(vertices) > MAX_VERTEX_LINES:
        lines.append(SummaryLine(tr("… and {count} more vertices in the CSV", count=len(vertices) - MAX_VERTEX_LINES)))
    lines.append(SummaryLine(tr("Nothing is written in the project: «Export vertices to CSV» saves this table in the file you choose")))
    return tuple(lines)


def capacity_text(item: Any) -> str:
    """El aviso de capacidad ``item`` (``res.advance_capacity_deficit`` o ``res.advance_no_capacity``, RF-022-20) **corto** y con cada cifra en el formato de su magnitud (UI-07: los m³, con un decimal):
    «A2»: déficit de 33 538,4 m³ de estéril esponjado (49 538,4 m³ frente a una capacidad de 16 000,0 m³). El texto del dominio lleva los decimales de la cifra exacta, que está en el hallazgo."""
    values = item.values
    period = str(values.get("period", item.period))
    if item.code == "res.advance_no_capacity":
        return tr("«{period}»: {waste} of swollen waste and nothing declared to put it in", period=period, waste=quantity(float(values["value"]), "m3"))
    return tr("«{period}»: deficit of {value} of swollen waste ({waste} against a capacity of {capacity})", period=period, value=quantity(float(values["value"]), "m3"),
              waste=quantity(float(values["waste"]), "m3"), capacity=quantity(float(values["capacity"]), "m3"))


def _signed(value: float, unit: str) -> str:
    """``value`` con su signo y el formato único de su magnitud: «+12 t», «−0,02 %»."""
    text = quantity(abs(value), unit)
    return f"+{text}" if value >= 0.0 else f"−{text}"


def dump_lines(calculation: Any) -> list[SummaryLine]:
    """Los avisos de los **destinos** de la 031 sobre los avances propuestos (``calculation.dumps``; RF-031-16): por cada plan del balance que lee este plan, una línea en alerta por periodo en que el estéril
    esponjado no cabe —el balance, el periodo, el déficit acumulado, los destinos llenos y el K máximo, con el texto del balance— y, si no se pudo comprobar, otra con su causa. **Sin destinos o con un balance que
    cabe, ninguna** (el resumen es el de siempre). Un cálculo sin el campo (anterior a la 031) tampoco."""
    from ..ops import core_provenance  # al usarlo: bl/ops importa bl/ui (ARQ-08)

    lines: list[SummaryLine] = []
    for item in getattr(calculation, "dumps", ()):
        for finding in item.findings:
            lines.append(SummaryLine(tr("Balance «{balance}»: {warning}", balance=item.name, warning=finding.text(language())), True))
        if item.problem is not None:
            lines.append(SummaryLine(tr("The dumps of the balance «{balance}» could not be checked with these advances: {cause}", balance=item.name, cause=core_provenance.error_text(item.problem)),
                                     True))
    return lines


def advances_summary(calculation: Any, *, version: str, all_lines: bool = False) -> tuple[SummaryLine, ...]:
    """El resumen de ``calculation`` (una ``reserves.advance_run.AdvanceCalculation``; nada escrito; RF-022-12, 13, 20): si **no se puede crear**, la causa (el frente, el periodo, lo alcanzable y el
    objetivo, RF-022-13) y que no se ha escrito nada; si se puede, el número de periodos y frentes, por periodo su fecha de fin, sus años y lo restaurado, por frente su posición, lo alcanzado de su
    objetivo y la diferencia (t o m³ y %; «fijado a mano» si lo está), **los avisos de capacidad con su déficit** y los hallazgos de las comprobaciones con su avance y su lugar, la diferencia de los
    momentos y lo que escribiría «Crear avances». Con ``all_lines`` (el informe de la orden), sin recortar y con las áreas «a dos estados»."""
    prepared = calculation.prepared
    plan = prepared.plan
    lines: list[SummaryLine] = []
    if not calculation.creatable:
        lines.append(SummaryLine(tr("The advances cannot be created: {reason}", reason=calculation.reason_text(language())), True))
        lines.extend(SummaryLine(item.text(language()), True) for item in prepared.warnings)
        lines.append(SummaryLine(tr("Nothing has been written in the project: correct it and calculate again")))
        return tuple(lines)
    outcome = calculation.outcome
    unit = "t" if outcome.magnitude == "t" else "m3"
    if all_lines:  # el informe lo dice; el diálogo no tiene sitio (UI-01): las cifras de cada fila llevan su unidad
        lines.append(SummaryLine(tr("{periods} periods and {fronts} fronts · {magnitude}", periods=len(plan.periods), fronts=len(plan.fronts),
                                    magnitude=tr("tonnes of useful material in situ") if unit == "t" else tr("cubic metres excavated"))))
    rows: list[SummaryLine] = []
    names = {item.code: item.shown for item in plan.periods}
    fronts = {item.code: item.shown for item in plan.fronts}
    for date in outcome.dates:
        restored = 0.0
        affected = 0.0
        if calculation.areas is not None:
            found = calculation.areas.period(date.period)
            restored, affected = found.total("restored_m2"), found.total("affected_m2")
        head = tr("«{period}» · until {date} · {years} · restored {restored}", period=names.get(date.period, date.period), date=date.end.isoformat(), years=_years_text(date.years),
                  restored=quantity(restored, "m2"))
        if all_lines:
            head = f"{head} · " + tr("not restored {affected}", affected=quantity(affected, "m2"))
        rows.append(SummaryLine(head))
        for item in outcome.results:
            if item.period != date.period:
                continue
            text = tr("«{period}» · «{front}»: position {position} · {reached} of {target} ({diff}, {pct})", period=names.get(item.period, item.period),
                      front=fronts.get(item.front, item.front), position=quantity(item.position_m, "m"), reached=quantity(item.reached, unit), target=quantity(item.target, unit),
                      diff=_signed(item.diff, unit), pct=_signed(item.diff_pct, "%"))
            rows.append(SummaryLine(f"{text} · " + tr("fixed by hand") if item.fixed else text))
    shown = rows if all_lines else rows[:MAX_ADVANCE_LINES]
    lines.extend(shown)
    if len(shown) < len(rows):
        lines.append(SummaryLine(tr("… and {count} more lines in the report", count=len(rows) - len(shown))))
    capacity = [item for item in calculation.findings if item.code in CAPACITY_CODES]
    others = [item for item in calculation.findings if item.code not in CAPACITY_CODES]
    worst = capacity if all_lines else sorted(capacity, key=lambda item: -(item.volume_m3 or 0.0))[:MAX_CAPACITY_LINES]
    shown_findings = others if all_lines else others[:MAX_ADVANCE_FINDINGS]
    lines.extend(SummaryLine(capacity_text(item), True) for item in worst)
    dumps = dump_lines(calculation)  # RF-031-16: el aviso de los destinos de la 031, antes de crear y sin impedirlo
    shown_dumps = dumps if all_lines else dumps[:MAX_DUMP_LINES]
    lines.extend(shown_dumps)
    lines.extend(SummaryLine(item.text(language()), True) for item in shown_findings)
    hidden = len(capacity) + len(others) - len(worst) - len(shown_findings) + len(dumps) - len(shown_dumps)
    if hidden:
        lines.append(SummaryLine(tr("… and {count} more warnings and findings in the report", count=hidden)))
    moments = calculation.moments
    if moments is not None and moments.total is not None:
        entry = moments.total.cut
        pct = "—" if entry.diff_pct is None else _signed(entry.diff_pct, "%")
        lines.append(SummaryLine(tr("Σ advances against the direct cubication: cut {diff} ({pct}), tolerance {tolerance}", diff=_signed(entry.diff_m3, "m3"), pct=pct,
                                    tolerance=quantity(float(moments.tolerance_pct), "%")), bool(entry.over)))
    lines.append(SummaryLine(tr("Nothing is written yet: «Create advances» writes the advances «{name}» of {version} and their tonnage", name=plan.shown, version=version)))
    return tuple(lines)


def default_figure_lines(project: Any, conn: sqlite3.Connection, plan: Plan, version: Any) -> tuple[str, ...]:
    """Las cifras del plan ``plan`` que están por defecto o sin confirmar (ADOPTADO «sin confirmar»: la tolerancia de calibración del 0,5 %, el año de 365,25 días, la magnitud en t…), cada una como
    «Tolerancia de calibración: 0,5 % [ADO] sin confirmar» (UI-03: el tipo de cada cifra por defecto, dicho en el diálogo de «Avances por periodo…» antes de calcular). Solo lee."""
    store = ParameterStore(project)
    main_keys, advanced_keys = _keys_of(plan)
    found: list[str] = []
    for key in (*main_keys, *advanced_keys):
        record = None if version is None else store.get(key, version=version.uid, conn=conn)
        if record is None:
            record = store.get(key, conn=conn)
        definition = param_definition(key)
        by_default = (definition is not None and definition.default is not None) if record is None else bool(record.unconfirmed)
        if by_default:
            found.append(tr("{name}: {value}", name=label_of(key), value=res_panels.record_text(record, key)))
    return tuple(found)


def show(title: str, lines: Sequence[SummaryLine], findings: int = 0) -> None:
    """Deja el resumen que dibuja el diálogo de crear (:func:`draw_summary`), con cuántos hallazgos tiene el cálculo (``findings``: con alguno, el resumen dibuja el botón de su ventana, T44)."""
    _SHOWN.title, _SHOWN.lines, _SHOWN.findings = title, tuple(lines), int(findings)


def clear() -> None:
    """Vacía el resumen y el estado «a medias»: cancelar, crear, cambiar de proyecto y desactivar Geoblender no dejan texto (UI-11)."""
    _SHOWN.title, _SHOWN.lines, _SHOWN.findings = "", (), 0
    _PENDING.text = ""


def set_pending(text: str) -> None:
    """Deja dicho que hay un cálculo de los avances hecho y sin crear (UI-14): lo enseña el panel del plan con sus botones hasta que se crea o se descarta."""
    _PENDING.text = text


def pending() -> str:
    """Lo que dice el estado «a medias» (vacío si no hay un cálculo sin crear)."""
    return _PENDING.text


def shown() -> tuple[str, tuple[SummaryLine, ...]]:
    """El título y las líneas del resumen que hay ahora."""
    return _SHOWN.title, _SHOWN.lines


def draw_summary(layout: Any, width_px: int) -> None:
    """El resumen en un diálogo de ``width_px``: su título y cada línea partida al ancho (``des_panels.draw_wrapped``), los avisos en ámbar (UI-28: ninguna etiqueta se corta)."""
    if _SHOWN.title:
        des_panels.draw_wrapped(layout, _SHOWN.title, width_px)
    for line in _SHOWN.lines:
        des_panels.draw_wrapped(layout, line.text, width_px, alert=line.alert)
    if _SHOWN.findings > 0:  # todos los hallazgos con su lugar y «Ir a»: el resumen recorta los que no caben (UI-01)
        layout.operator(SHOW_FINDINGS, text=tr("Show the findings…"), icon="VIEWZOOM", translate=False).source = "held"


def draw_lines(layout: Any, lines: Sequence[SummaryLine], width_px: int) -> None:
    """``lines`` (de :func:`vertices_summary`) en un diálogo de ``width_px``, cada una partida al ancho y los avisos en ámbar (UI-28: ninguna etiqueta se corta)."""
    for line in lines:
        des_panels.draw_wrapped(layout, line.text, width_px, alert=line.alert)


def draw_text(layout: Any, text: str, width_px: int, *, alert: bool = False) -> None:
    """``text`` partido al ancho de un diálogo de ``width_px`` (``des_panels.draw_wrapped``): ninguna etiqueta se corta (UI-28)."""
    des_panels.draw_wrapped(layout, text, width_px, alert=alert)


# --- El panel «Plan de avances» (T42) -------------------------------------------------------------------------------------------------------

PLAN_PANEL = "GEOBLENDER_PT_res_plan"
"""El panel de la barra N y su ventana (``wm.call_panel``): la abre ``geoblender.res_edit_stages``."""
ITEMS_LIST = "GEOBLENDER_UL_res_plan_items"
PICKS_LIST = "GEOBLENDER_UL_res_plan_picks"
PLAN_ORDER = 4
"""Su sitio en la pestaña (tras Elemento activo, Inventario y Cubicaciones)."""
PLAN_UNITS = 36
"""Su ancho como ventana, en unidades de la interfaz (el de la ventana de la cubicación)."""
PLAN_WIDTH_PX = PLAN_UNITS * 20
PLAN_ROWS = 3
"""Las filas que enseña cada lista antes de desplazarse."""
NOT_SHOWN = "—"
TRANSLATION_CONTEXT = "Geoblender"
EDIT_STAGES = "geoblender.res_edit_stages"
EDIT_PLAN = "geoblender.res_edit_plan_plan"
EDIT_PERIOD = "geoblender.res_edit_plan_period"
EDIT_FRONT = "geoblender.res_edit_plan_front"
EDIT_FILL = "geoblender.res_edit_plan_fill"
EDIT_PRODUCTION = "geoblender.res_edit_plan_production"
REMOVE_ITEM = "geoblender.res_remove_plan_item"
PRODUCTION_VALUES = ("start_date", "magnitude", "production", "restore_lag_m", "restore_angle_deg", "turn_radius_m")
"""Las cifras de la caja «Producción y restauración» (``production`` es la de la magnitud del plan: t/año o m³/año)."""
FRONT_FIELDS = ("frente", "front")
"""Los nombres de campo (en minúsculas) con que una capa de arranque nombra el frente de cada entidad (por su código o su nombre): el que propone «Avances por periodo…» y el que mira el aviso del diálogo del frente."""
MAX_SEEN = 6
"""Cuántos valores del campo «frente» de una capa nombra el aviso del diálogo del frente (los demás, «…»)."""
ADVANCED_VALUES = ("days_per_year", "tolerance_pct")
"""Las cifras avanzadas de la caja: el año de cálculo (D-19) y la tolerancia de calibración (D-5), ADOPTADAS «sin confirmar»."""


@dataclass(eq=False)
class _Choices:
    """Lo leído del proyecto para los diálogos del plan (listas vivas del módulo: Blender no copia lo que devuelve un ``items``): las fases de la última partición de la versión activa, las capas de
    arranque (líneas y puntos), los perfiles de banco (por su código, con su nombre) y las superficies."""

    phases: list[str] = field(default_factory=list)
    starts: list[tuple[str, str, str]] = field(default_factory=list)
    profiles: list[tuple[str, str, str]] = field(default_factory=list)
    surfaces: list[tuple[str, str, str]] = field(default_factory=list)
    partition: str = ""
    start_values: dict[str, tuple[str, tuple[str, ...]]] = field(default_factory=dict)
    """De cada capa de arranque con un campo «frente» (:data:`FRONT_FIELDS`) de texto: ``(el campo, sus valores distintos)``; lo que mira :func:`start_warning` (T68, E-3)."""


@dataclass(eq=False)
class _Plan:
    """De qué proyecto, versión e idioma es lo leído (``key``), el motivo de no poder editar (``reason``: se lee al refrescar, no al dibujar) y si hay una lectura pedida (``pending``)."""

    key: tuple[str, str, str] | None = None
    reason: str = ""
    pending: bool = False
    filling: bool = False
    error: str = ""
    findings: tuple[str, int] | None = None
    """El plan elegido y cuántos hallazgos tiene guardados en la versión activa (``None``: sin avances creados en ella; se lee al refrescar, no al dibujar)."""


_CHOICES = _Choices()
_PLAN = _Plan()


def choices() -> _Choices:
    """Lo leído para los diálogos (de la última lectura del panel, :func:`refresh_plan`)."""
    return _CHOICES


def plan_view() -> Any | None:
    """``WindowManager.geoblender_res_panels`` (``None`` sin la extensión registrada)."""
    manager = getattr(bpy.context, "window_manager", None)
    return getattr(manager, WINDOW_MANAGER_PROPERTY, None)


def _edit_reason() -> str:
    """Por qué no se puede editar el plan ahora (solo lectura, versión no editable, sin versión activa), o ""; con lo ya leído: no lee el proyecto."""
    from ..ops import res_plan  # al usarlo: bl/ops importa bl/ui (ARQ-08)

    reason = res_plan.reason_of(EDIT_STAGES)
    if reason:
        return reason
    if scene_versions.active_version() is None:
        return tr("Choose the active version first: Project ▸ Versions ▸ Active version")
    return ""


_FAMILY_PREFIX = re.compile(r"[a-z]+_[a-z]+_")


def surface_label(dataset: str) -> str:
    """El nombre de una superficie como se lee: sin el prefijo de su familia (``gis_dtm_final`` → ``final``; UI-08: nunca una clave interna); el nombre que no lo lleva, tal cual."""
    found = _FAMILY_PREFIX.match(dataset)
    return dataset[found.end():] or dataset if found is not None else dataset


def _years_text(years: float) -> str:
    return tr("{years} years", years=format_number(years, 2))


def _percent_text(value: float) -> str:
    return quantity(value, "%")


def _mode_text(mode: str | None) -> str:
    if mode == "years":
        return tr("By duration")
    if mode == "target":
        return tr("By target")
    if mode == "rest":
        return tr("The rest")
    return tr("Mode not chosen")


def _kind_text(kind: str) -> str:
    return tr("Hole fill") if kind == "fill" else tr("Dump")


def _magnitude_unit(magnitude: str) -> str:
    return "t" if magnitude == "t" else "m3"


def _dates_of(plan: Plan) -> dict[str, Any]:
    """Las fechas y duraciones CALCULADAS de los periodos (``reserves.advance_calendar``) por código; «el resto» no se calcula aquí (necesita el total alcanzable de los dominios: lo da el cálculo de
    los avances). Un plan al que aún le falta algo (la producción, la fecha de inicio…) no da ninguna."""
    from ...reserves import advance_calendar  # al usarlo: habilitar no carga el cálculo

    try:
        rest = next((item for item in plan.periods if item.is_rest), None)
        shown = plan.without_period(rest.code) if rest is not None else plan
        return {item.period: item for item in advance_calendar.schedule(shown)}
    except (GeoblenderError, ValueError, KeyError):
        return {}


def _share_lines(plan: Plan, front_code: str | None = None, period_code: str | None = None) -> list[str]:
    """«Reparto: Frente oeste 50 %, Frente sur 50 %» de un periodo o «Reparto: Periodo 1 50 %, Periodo 2 50 %» de un frente (una sola línea): lo que hay declarado."""
    lines: list[str] = []
    if period_code is not None:
        parts = [f"{front.shown} {_percent_text(front.shares[period_code])}" for front in plan.fronts if period_code in front.shares]
        if parts:
            lines.append(tr("Share: {share}", share=", ".join(parts)))
        return lines
    front = plan.front(str(front_code))
    parts = [f"{period.shown} {_percent_text(front.shares[period.code])}" for period in plan.periods if period.code in front.shares]
    if parts:  # una sola línea con todos los periodos: la ficha del frente cabe en la ventana del panel (T59; UI-01)
        lines.append(tr("Share: {share}", share=", ".join(parts)))
    return lines


def _period_rows(plan: Plan) -> list[tuple[str, str, str, str, bool]]:
    """(código, nombre, detalle, información, falta algo) de cada periodo."""
    magnitude = plan.effective_magnitude
    dates = _dates_of(plan)
    rows = []
    for item in plan.periods:
        shown = dates.get(item.code)
        parts = [_mode_text(item.mode)]
        lacks = item.mode is None
        if item.mode == "years":
            lacks = item.years is None
            parts.append(_years_text(item.years) if item.years is not None else tr("duration missing"))
        elif item.mode == "target":
            target = item.target(magnitude)
            lacks = target is None
            parts.append(shown_value(target, _magnitude_unit(magnitude), language()) if target is not None else tr("target missing"))
        if shown is not None:
            parts.append(tr("until {date}", date=shown.end.isoformat()))
        info = []
        if shown is not None:
            info.append(tr("Ends on {date} after {years} (calculated)", date=shown.end.isoformat(), years=_years_text(shown.years)))
        elif item.is_rest:
            info.append(tr("It takes what is left until the domains of the fronts run out"))
        info.extend(_share_lines(plan, period_code=item.code))
        rows.append((item.code, item.name, " · ".join(parts), "\n".join(info), lacks))
    return rows


def _front_rows(plan: Plan, names: dict[str, str]) -> list[tuple[str, str, str, str, bool]]:
    """(código, nombre, detalle, información, falta algo) de cada frente; el perfil, con el nombre que le dio la persona."""
    rows = []
    for item in plan.fronts:
        azimuth = f"{format_number(item.azimuth_deg, 2)}°" if item.azimuth_deg is not None else NOT_SHOWN
        if item.mode == "azimuth":
            mode = tr("By azimuth: {azimuth}", azimuth=azimuth)
        elif item.mode == "distance":
            mode = tr("By distance")
        else:
            mode = tr("Mode not chosen")
        lacks = item.mode is None or None in (item.profile, item.final, item.start) or (item.mode == "azimuth" and item.azimuth_deg is None)
        info = [tr("Phases: {phases}", phases=", ".join(item.domain)), tr("Code: {code} (it names the front in the start layer)", code=item.code)]
        if item.mode == "azimuth":
            info.append(tr("Advance azimuth: {azimuth} (the direction the excavation moves towards, clockwise from north)", azimuth=azimuth))
        info.append(tr("Start layer: {layer}", layer=constraint_panels.layer_label(item.start) if item.start else NOT_SHOWN))
        info.append(tr("Bench profile: {profile}", profile=names.get(item.profile or "", item.profile or NOT_SHOWN)))
        info.append(tr("Final surface: {surface}", surface=surface_label(item.final) if item.final else NOT_SHOWN))
        if item.z_ref_m is not None:
            info.append(tr("Reference elevation: {value} (fixed by you)", value=quantity(item.z_ref_m, "m")))
        else:
            info.append(tr("Reference elevation: calculated from the ground of its phases (you can fix it)"))
        info.extend(_share_lines(plan, front_code=item.code))
        rows.append((item.code, item.name, mode, "\n".join(info), lacks))
    return rows


def _fill_rows(plan: Plan) -> list[tuple[str, str, str, str, bool]]:
    rows = []
    for item in plan.fills:
        period = next((found.shown for found in plan.periods if found.code == item.period), NOT_SHOWN)
        info = [tr("Surface: {surface}", surface=surface_label(item.surface) if item.surface else NOT_SHOWN), tr("The surface is the complete shape at the end of the period: it is not a thickness")]
        rows.append((item.code, item.name, f"{_kind_text(item.kind)} · {period}", "\n".join(info), not item.surface))
    return rows


def _put_items(collection: Any, rows: Sequence[tuple[str, str, str, str, bool]]) -> None:
    collection.clear()
    for code, name, detail, info, alert in rows:
        item = collection.add()
        item.name, item.code, item.detail, item.info, item.alert = name, code, detail, info, alert


def label_of(key: str) -> str:
    """El nombre de la cifra ``key`` en el idioma de Geoblender (el de su definición, sin los códigos del plan: UI-08)."""
    found = param_definition(key)
    return translate(language(), found.label_msgid) if found is not None and found.label_msgid else key


def _figure(store: ParameterStore, conn: sqlite3.Connection, key: str, version: Any) -> tuple[str, bool]:
    """«Etiqueta: valor [tipo] sin confirmar» de la cifra ``key``: el valor propio de la versión activa y, si no lo tiene, el del proyecto; sin ninguno, lo que registraría su primera lectura (el valor
    por defecto con su tipo, «sin confirmar», o «sin valor [HIP]»). Y si es una hipótesis o está sin confirmar (para decirlo una vez, UI-09)."""
    record = None if version is None else store.get(key, version=version.uid, conn=conn)
    if record is None:
        record = store.get(key, conn=conn)
    shown = res_panels.record_text(record, key)
    if record is None:
        found = param_definition(key)
        flagged = found is not None and (str(found.kind) == "HIPÓTESIS" or found.default is not None)
    else:
        flagged = str(record.kind) == "HIPÓTESIS" or bool(record.unconfirmed)
    return tr("{name}: {value}", name=label_of(key), value=shown), flagged


def _keys_of(plan: Plan) -> tuple[tuple[str, ...], tuple[str, ...]]:
    magnitude = plan.effective_magnitude
    main = tuple(res_params.plan_key(plan.code, "production_" + magnitude if value == "production" else value) for value in PRODUCTION_VALUES)
    advanced = tuple(res_params.plan_key(plan.code, value) for value in ADVANCED_VALUES)
    return main, advanced


def _lines(collection: Any, texts: Sequence[tuple[str, bool]]) -> None:
    collection.clear()
    for text, alert in texts:
        line = collection.add()
        line.name, line.alert = text, alert


def forget_plan() -> None:
    """Olvida lo leído del plan (otro proyecto, otra versión, desactivar Geoblender): la siguiente vez se lee de nuevo; deja vacía la vista y quita el temporizador."""
    if bpy.app.timers.is_registered(_read_later):
        bpy.app.timers.unregister(_read_later)
    _PLAN.key, _PLAN.reason, _PLAN.pending, _PLAN.error, _PLAN.findings = None, "", False, "", None
    _CHOICES.phases, _CHOICES.starts, _CHOICES.profiles, _CHOICES.surfaces, _CHOICES.partition = [], [], [], [], ""
    _CHOICES.start_values = {}
    shown = plan_view()
    if shown is None:
        return
    for name in ("plans", "plan_periods", "plan_fronts", "plan_fills", "plan_values", "plan_advanced_values", "plan_notes"):
        getattr(shown, name).clear()
    shown.plan_project, shown.plan_version, shown.plan_code = "", "", ""


def _read_choices(project: Any, conn: sqlite3.Connection, version_uid: str) -> None:
    """Las listas de los diálogos: las fases de la última partición de la versión activa, las capas de líneas y de puntos (el arranque de un frente), los perfiles de banco y las superficies."""
    from ...design import profiles as design_profiles  # al usarlo: habilitar no carga el diseño
    from ...reserves import phases_layer

    found = plan_state.partitions(conn, version_uid) if version_uid else ()
    _CHOICES.partition = found[-1].name if found else ""
    _CHOICES.phases = [item.name for item in phases_layer.read_partition(conn, found[-1].locator).phases] if found else []
    names = design_profiles.profile_names(conn)
    about = tr("Bench profile of the project")
    _CHOICES.profiles = [(code, name, about) for code, name in names.items()] or [(NOT_SHOWN, NOT_SHOWN, tr("There are no bench profiles: Design ▸ Bench profiles…"))]
    layers = [(name, kind) for name, kind in constraint_panels.search_layers(project) if kind in ("line", "point")]
    _CHOICES.starts = [(name, constraint_panels.layer_label(name), tr("Layer of lines") if kind == "line" else tr("Layer of points")) for name, kind in layers] or [
        (NOT_SHOWN, NOT_SHOWN, tr("There are no layers of lines or points in the project"))]
    surfaces = [item.name for item in res_surfaces.surface_choices(project, version_uid=version_uid) if item.revision is None and not item.name.startswith(des_panels.CODE_GRID_PREFIXES)]
    of_version, of_project = tr("A grid of the active version"), tr("A grid of the project")
    _CHOICES.start_values = _start_values(project, conn, [name for name, _kind in layers])
    _CHOICES.surfaces = [(name, surface_label(name), of_version if name.startswith(("res_", "des_")) else of_project) for name in surfaces] or [
        (NOT_SHOWN, NOT_SHOWN, tr("There are no surfaces in the project"))]


def _start_values(project: Any, conn: sqlite3.Connection, names: Sequence[str]) -> dict[str, tuple[str, tuple[str, ...]]]:
    """De cada capa de ``names`` que tiene un campo de texto «frente» (:data:`FRONT_FIELDS`), ``(el campo, sus valores distintos)``: lo que el diálogo del frente compara con el código y el nombre del
    frente antes de calcular (T68, E-3). Una capa que no se puede leer no sale (el panel no falla por ella)."""
    from ...gis import store as gis_store  # al usarlo: habilitar no lo carga

    found: dict[str, tuple[str, tuple[str, ...]]] = {}
    if not names:
        return found
    try:
        for source in gis_store.feature_sources(project, list(names)):
            column = next((item for item in source.columns if item.sql_type == "TEXT" and item.field.lower() in FRONT_FIELDS), None)
            if column is None:
                continue
            rows = conn.execute(f'SELECT DISTINCT "{column.column}" FROM "{source.table}" LIMIT 200').fetchall()
            found[source.name] = (column.field, tuple(dict.fromkeys(str(value).strip() for (value,) in rows if value is not None and str(value).strip())))
    except (GeoblenderError, ValueError, sqlite3.Error):
        LOGGER.warning("No se pudieron leer los valores del campo del frente de las capas de arranque", exc_info=True)
    return found


def front_code(code: str, name: str) -> str:
    """El código del frente que se edita: el suyo si ya existe (no cambia nunca); si es nuevo, el que le dará su nombre entre los frentes del plan elegido (``""`` sin nombre); lo que enseña el
    diálogo del frente («Código: frente_1»: el valor que lo nombra en la capa de arranque; T68, E-3)."""
    from ...reserves.plan_model import element_code  # al usarlo: habilitar no carga el dominio

    if code:
        return code
    shown = plan_view()
    taken = [row.code for row in shown.plan_fronts] if shown is not None else []
    try:
        return element_code("front", name, taken) if name.strip() else ""
    except ValueError:
        return ""


def start_warning(layer: str, code: str, name: str) -> str:
    """Lo que avisa el diálogo del frente al elegir la capa de arranque ``layer`` (T68, E-3; UI-09, UI-13): si la capa tiene un campo «frente» y **ninguno de sus valores es el código ni el nombre**
    del frente, el valor que debe tener, el campo y los valores que tiene la capa, y qué hacer; ``""`` si hay uno que lo nombra, si la capa no tiene ese campo (es de un solo frente) o no se ha leído."""
    found = _CHOICES.start_values.get(layer)
    if found is None:
        return ""
    field, values = found
    wanted = {code.strip().casefold(), name.strip().casefold()} - {""}
    if any(value.casefold() in wanted for value in values):
        return ""
    shown = ", ".join(f"«{value}»" for value in values[:MAX_SEEN]) + (" …" if len(values) > MAX_SEEN else "") if values else NOT_SHOWN
    return tr("No feature of the layer «{layer}» has the value «{code}» in its field «{field}» (the code of this front; «{name}», its name, also works). The layer has the values {values}. "
              "Write it in the layer or give the front a name the layer already has", layer=constraint_panels.layer_label(layer), code=code, field=field, name=name.strip() or code, values=shown)


def no_profiles() -> bool:
    """Si el proyecto no tiene ningún perfil de banco que ofrecer al frente (la lista leída solo tiene el «—»)."""
    return not [item for item in _CHOICES.profiles if item[0] != NOT_SHOWN]


def _counts(conn: sqlite3.Connection, code: str) -> tuple[int, int]:
    """Cuántos periodos y frentes tiene el plan ``code`` (para la lista de planes)."""
    from ...reserves import plan_store

    periods = int(conn.execute(f"SELECT COUNT(*) FROM {plan_store.PERIOD_TABLE} WHERE plan = ?", (code,)).fetchone()[0])
    fronts = int(conn.execute(f"SELECT COUNT(*) FROM {plan_store.FRONT_TABLE} WHERE plan = ?", (code,)).fetchone()[0])
    return periods, fronts


def refresh_plan(project: Any) -> None:
    """Vuelve a leer de ``project`` lo que enseña el panel «Plan de avances» (RF-022-08, 10, 15; nunca al dibujar): los planes del proyecto, del elegido sus periodos, frentes, rellenos y escombreras y
    sus cifras con su tipo en la versión activa, y las listas de los diálogos. Si no se puede leer, el error sigue y la vista queda como estaba."""
    from ...design import profiles as design_profiles  # al usarlo: habilitar no carga el diseño
    from ...reserves import plan_findings, plan_store

    shown = plan_view()
    if shown is None:
        return
    version = scene_versions.active()
    version_uid = "" if version is None else version.uid
    _PLAN.filling = True
    try:
        with project.read() as conn:
            stored = plan_store.read_plans(conn)
            same = shown.plan_project == project.uid and any(item.code == shown.plan_code for item in stored)
            code = shown.plan_code if same else (stored[0].code if stored else "")
            plan = plan_store.read_plan(project, code, version=version_uid or None, conn=conn) if code else None
            _read_choices(project, conn, version_uid)
            names = design_profiles.profile_names(conn)
            store = ParameterStore(project)
            figures: list[tuple[str, bool]] = []
            advanced: list[tuple[str, bool]] = []
            if plan is not None:
                main_keys, advanced_keys = _keys_of(plan)
                figures = [_figure(store, conn, key, version) for key in main_keys]
                advanced = [_figure(store, conn, key, version) for key in advanced_keys]
            lacks: tuple[str, ...] = ()
            restoration: tuple[str, ...] = ()
            if plan is not None:  # lo que falta de verdad para calcular (los que exige la preparación; T68, E-2)
                from ...reserves import plan_lacking  # al usarlo: habilitar no carga el dominio

                resolved = store.resolve_many(conn, list(plan_lacking.required_keys(plan)), (VERSION_SCOPE, PROJECT_SCOPE), version=version_uid) if version_uid else {}
                lacks = plan_lacking.lacking(plan, resolved, restored=False) if version_uid else tuple(plan.missing())
                restoration = plan_lacking.restoration_keys(plan)
            counts = {item.code: _counts(conn, item.code) for item in stored}
            found = plan_findings.count_advance_findings(conn, code, version_uid) if code else None
        shown.plans.clear()
        for item in stored:
            row = shown.plans.add()
            row.name, row.code = item.name, item.code
            periods, fronts = counts[item.code]
            row.detail = tr("{periods} periods · {fronts} fronts", periods=periods, fronts=fronts)
        shown.plan_index = next((index for index, item in enumerate(stored) if item.code == code), -1)
        shown.plan_code, shown.plan_project = code, project.uid
        shown.plan_version = version_uid
        _put_items(shown.plan_periods, _period_rows(plan) if plan is not None else ())
        _put_items(shown.plan_fronts, _front_rows(plan, names) if plan is not None else ())
        _put_items(shown.plan_fills, _fill_rows(plan) if plan is not None else ())
        for index, collection in (("period_index", "plan_periods"), ("front_index", "plan_fronts"), ("fill_index", "plan_fills")):
            count = len(getattr(shown, collection))
            setattr(shown, index, min(max(getattr(shown, index), 0), max(count - 1, 0)))
        _lines(shown.plan_values, figures)
        _lines(shown.plan_advanced_values, advanced)
        notes: list[tuple[str, bool]] = []
        if plan is not None:
            from ...reserves import plan_lacking

            profile_names = dict(names)
            if lacks:
                listed = ", ".join(plan_lacking.names_list(plan, lacks, language(), profile_names))
                notes.append((tr("To calculate the advances there are still {count} values to define in this plan: {names}", count=len(lacks), names=listed) if len(lacks) > 1
                              else tr("To calculate the advances there is still 1 value to define in this plan: {names}", names=listed), True))
            if restoration:
                listed = ", ".join(plan_lacking.names_list(plan, restoration, language(), profile_names))
                notes.append((tr("With a restored surface the plan needs, besides: {names} (Production and restoration ▸ Restoration…). Without it the advances have no progressive restoration",
                                 names=listed), True))
            if any(flagged for _text, flagged in (*figures, *advanced)):
                notes.append((tr("Each figure shows its type in brackets. An assumption has no default value: you declare it in the dialog. «unconfirmed» marks a figure adopted by default that "
                                 "is still to be confirmed"), False))
        _lines(shown.plan_notes, notes)
        _PLAN.key = (project.uid, version_uid, language())
        _PLAN.findings = None if found is None else (code, found)
        _PLAN.reason = _edit_reason()
    finally:
        _PLAN.filling = False


def plan_chosen() -> None:
    """Se eligió otro plan en la lista del panel: se leen sus periodos, frentes y rellenos (no al rellenar la lista)."""
    shown = plan_view()
    project = project_session.current()
    if shown is None or project is None or _PLAN.filling:
        return
    index = shown.plan_index
    if 0 <= index < len(shown.plans) and shown.plans[index].code != shown.plan_code:
        shown.plan_code = shown.plans[index].code
        try:
            refresh_plan(project)
        except (GeoblenderError, sqlite3.Error, OSError, ValueError):
            LOGGER.warning("No se pudo leer el plan elegido", exc_info=True)


def on_project_read(project: Any) -> None:
    """Lo que hace la escucha de los indicadores de la procedencia cada vez que el proyecto cambió: si el panel ya había leído este proyecto, lo vuelve a leer (una edición, otra versión)."""
    key = _PLAN.key
    if key is None or key[0] != project.uid:
        return
    try:
        refresh_plan(project)
    except (GeoblenderError, sqlite3.Error, OSError, ValueError):
        LOGGER.warning("No se pudo volver a leer el plan de avances", exc_info=True)


def _read_later() -> None:
    """El temporizador de la primera lectura del panel (un panel no lee el proyecto al dibujar)."""
    _PLAN.pending = False
    project = project_session.current()
    if project is None:
        return
    try:
        refresh_plan(project)
        _PLAN.error = ""
    except (GeoblenderError, sqlite3.Error, OSError, ValueError) as exc:
        LOGGER.warning("No se pudo leer el plan de avances", exc_info=True)
        _PLAN.error = str(exc)
    manager = getattr(bpy.context, "window_manager", None)
    for window in getattr(manager, "windows", ()) or ():
        for area in window.screen.areas:
            area.tag_redraw()


def _request_read() -> None:
    if not _PLAN.pending and not bpy.app.timers.is_registered(_read_later):
        _PLAN.pending = True
        bpy.app.timers.register(_read_later, first_interval=0.0)


def is_old(project: Any) -> bool:
    """Si lo leído no es el de este proyecto, esta versión activa y este idioma (el panel pide leerlo de nuevo)."""
    return _PLAN.key != (project.uid, scene_versions.active_version() or "", language())


# --- Dibujo ---------------------------------------------------------------------------------------------------------------------------------


def _wrapped(layout: Any, text: str, width: float, *, icon: str = "NONE", alert: bool = False) -> None:
    column = layout.column(align=True)
    column.alert = alert
    labels.draw_wrapped(column, text, width, icon=icon)


SECTIONS = ("show_plan_periods", "show_plan_fronts", "show_plan_fills", "show_plan_figures")
"""Los pliegues del panel del plan (T59; H3-2: de ≈ 985 px a lo que cabe en la ventana): **una sola sección abierta** (:func:`section_opened`); por defecto, la de los periodos."""
_FOLDING = [False]


def section_opened(view: Any, name: str) -> None:
    """Se abrió el pliegue ``name`` del panel: se cierran los demás (el panel cabe en la ventana a 1,0, 1,25 y 1,5556; UI-01); cerrarlo no abre otro."""
    if _FOLDING[0] or not bool(getattr(view, name, False)):
        return
    _FOLDING[0] = True
    try:
        for other in SECTIONS:
            if other != name and bool(getattr(view, other, False)):
                setattr(view, other, False)
    finally:
        _FOLDING[0] = False


def _fold(box: Any, shown: Any, prop: str, title: str, *, count: int | None = None, incomplete: bool = False) -> bool:
    """La cabecera plegable de una sección del panel (UI-05: como las de Blender), con cuántas filas tiene y, si a alguna le falta algo, **dicho con texto** (UI-31: no solo el color); si está abierta."""
    opened = bool(getattr(shown, prop))
    text = title if count is None else tr("{title} ({count})", title=title, count=count)
    if incomplete:
        text = tr("{text} · incomplete", text=text)
    row = box.row()
    row.alert = incomplete
    row.prop(shown, prop, text=text, icon="TRIA_DOWN" if opened else "TRIA_RIGHT", emboss=False, translate=False)
    return opened


def _draw_list(layout: Any, shown: Any, width: float, *, title: str, section: str, list_id: str, collection: str, index: str, edit: str, kind: str, empty: str, editable: bool) -> None:
    """Una lista del plan, como sección plegable —su cabecera con las filas que tiene, las filas con su nombre, «Añadir», «Editar…» y «Quitar» y lo de la fila elegida— (RF-022-08, 10, 15). Desactivada con su
    motivo si la versión no se edita (UI-13)."""
    box = layout.box()
    rows = getattr(shown, collection)
    if not _fold(box, shown, section, title, count=len(rows), incomplete=any(row.alert for row in rows)):
        return
    if not len(rows):
        _wrapped(box, empty, width, icon="INFO")
    else:
        box.template_list(ITEMS_LIST, list_id, shown, collection, shown, index, rows=PLAN_ROWS)
    chosen = rows[min(max(getattr(shown, index), 0), len(rows) - 1)] if len(rows) else None
    row = box.row(align=True)
    row.enabled = editable
    add = row.operator(edit, text=tr("Add"), icon="ADD", translate=False)
    add.code = ""
    sub = row.row(align=True)
    sub.enabled = editable and chosen is not None
    change = sub.operator(edit, text=tr("Edit…"), icon="GREASEPENCIL", translate=False)
    change.code = "" if chosen is None else chosen.code
    gone = row.row(align=True)
    gone.enabled = editable and chosen is not None
    gone.separator()
    remove = gone.operator(REMOVE_ITEM, text=tr("Remove"), icon="TRASH", translate=False)
    remove.kind, remove.code = kind, "" if chosen is None else chosen.code
    if chosen is not None:
        detail = box.box()
        _wrapped(detail, f"{chosen.name}: {chosen.detail}" if chosen.detail else chosen.name, width, alert=chosen.alert, icon="ERROR" if chosen.alert else "NONE")
        for line in str(chosen.info).splitlines():
            _wrapped(detail, line, width)


def _draw_figures(layout: Any, shown: Any, width: float, *, editable: bool) -> None:
    """La sección «Producción y restauración»: las cifras con su tipo, lo avanzado plegado (UI-02), los botones de sus diálogos (uno bajo el otro: cada botón con su texto cabe en el ancho entero de la
    barra) y, plegado, **el origen con que se declaran** estos valores (RF-008-01)."""
    figures = layout.box()
    if not _fold(figures, shown, "show_plan_figures", tr("Production and restoration")):
        return
    for line in shown.plan_values:
        _wrapped(figures, line.name, width)
    fold = figures.row()
    fold.prop(shown, "show_plan_advanced", text=tr("Advanced"), icon="TRIA_DOWN" if shown.show_plan_advanced else "TRIA_RIGHT", emboss=False, translate=False)
    if shown.show_plan_advanced:
        for line in shown.plan_advanced_values:
            _wrapped(figures, line.name, width)
    buttons = figures.column(align=True)
    buttons.enabled = editable
    buttons.operator(EDIT_PRODUCTION, text=tr("Production…"), icon="GREASEPENCIL", translate=False).part = "PRODUCTION"
    buttons.operator(EDIT_PRODUCTION, text=tr("Restoration…"), icon="GREASEPENCIL", translate=False).part = "RESTORATION"
    figures.row().prop(shown, "show_plan_origin", text=tr("Origin of the values"), icon="TRIA_DOWN" if shown.show_plan_origin else "TRIA_RIGHT", emboss=False, translate=False)
    if shown.show_plan_origin:
        origin = figures.column()
        origin.use_property_split = True
        origin.prop(shown, "origin_kind", text=tr("Type"), translate=False)
        origin.prop(shown, "origin_source", text=tr("Source"), translate=False)
        origin.prop(shown, "origin_by", text=tr("Decided by"), translate=False)
        origin.prop(shown, "origin_reason", text=tr("Reason"), translate=False)


COMPUTE_ADVANCES = "geoblender.res_compute_advances"


def _draw_pending(layout: Any, width: float) -> None:
    """El cálculo de los avances hecho y sin crear (UI-14: el trabajo a medias se ve y se retoma o se descarta sin pérdida): lo dice y ofrece «Retomar el cálculo» (abre la ventana de crear con su
    resumen) y, **aparte**, con su icono y su texto, «Descartar el cálculo» (UI-20). Lo dibuja de lo ya dicho: no lee el proyecto."""
    if not _PENDING.text:
        return
    box = layout.box()
    _wrapped(box, _PENDING.text, width, icon="TIME")
    row = box.row(align=True)
    row.operator(COMPUTE_ADVANCES, text=tr("Resume the calculation"), icon="PLAY", translate=False).confirm = True
    gone = row.row(align=True)
    gone.separator()
    gone.operator(COMPUTE_ADVANCES, text=tr("Discard the calculation"), icon="TRASH", translate=False).discard = True


def draw_findings_link(layout: Any, width: float, code: str | None, count: int | None) -> None:
    """Los hallazgos guardados de los avances creados del plan ``code`` (``count``; ``None``: ninguno creado, no dibuja nada) y, si hay, el botón «Mostrar los hallazgos…» de su ventana (T44; RF-022-30): se
    puede pulsar con el proyecto en solo lectura, que no escribe. Lo dibuja de lo ya leído: no lee el proyecto."""
    if count is None:
        return
    box = layout.box()
    if count <= 0:
        _wrapped(box, tr("The advances created in this version have no findings"), width)
        return
    _wrapped(box, tr("{count} findings in the advances created in this version", count=count), width, icon="ERROR")
    button = box.operator(SHOW_FINDINGS, text=tr("Show the findings…"), icon="VIEWZOOM", translate=False)
    button.source, button.code = "advances", str(code)


def draw_plan(layout: Any, context: Any, *, popover: bool = False) -> None:
    """N ▸ Planificación ▸ Plan de avances y su ventana (``popover``), de lo ya leído (RF-022-08, 10, 15; UI-01 a UI-04, UI-07, UI-21, UI-29): los planes, las tres listas con «Añadir», «Editar…» y «Quitar», la
    caja «Producción y restauración» con el tipo de cada cifra y, plegado, su origen. No lee el proyecto: si lo leído es viejo, pide leerlo (:func:`_request_read`)."""
    width = labels.dialog_width(PLAN_WIDTH_PX) if popover else labels.sidebar_width(context)
    shown = plan_view()
    project = project_session.current()
    if shown is None or project is None:
        _wrapped(layout, tr("No project is open"), width, icon="INFO")
        return
    _draw_pending(layout, width)
    if is_old(project):
        _request_read()
        _wrapped(layout, tr("Reading the advances plan…"), width, icon="TIME")
        return
    reason = _PLAN.reason
    editable = not reason
    if reason:
        _wrapped(layout, reason, width, icon="INFO")
    box = layout.box()
    box.label(text=tr("Advances plans"), translate=False)
    if not len(shown.plans):
        _wrapped(box, tr("There is no advances plan: create the first one with «New plan…»"), width, icon="INFO")
    else:
        box.template_list(ITEMS_LIST, "plans", shown, "plans", shown, "plan_index", rows=PLAN_ROWS)
    chosen = shown.plans[min(max(shown.plan_index, 0), len(shown.plans) - 1)] if len(shown.plans) else None
    row = box.row(align=True)
    row.enabled = editable
    add = row.operator(EDIT_PLAN, text=tr("New plan…"), icon="ADD", translate=False)
    add.code = ""
    sub = row.row(align=True)
    sub.enabled = editable and chosen is not None
    rename = sub.operator(EDIT_PLAN, text=tr("Rename…"), icon="GREASEPENCIL", translate=False)
    rename.code = "" if chosen is None else chosen.code
    gone = row.row(align=True)
    gone.enabled = editable and chosen is not None
    gone.separator()
    remove = gone.operator(REMOVE_ITEM, text=tr("Remove"), icon="TRASH", translate=False)
    remove.kind, remove.code = "PLAN", "" if chosen is None else chosen.code
    if chosen is None:
        return
    _wrapped(box, f"{chosen.name}: {chosen.detail}", width)
    if _PLAN.findings is not None:
        draw_findings_link(layout, width, *_PLAN.findings)
    _draw_list(layout, shown, width, title=tr("Periods"), section="show_plan_periods", list_id="periods", collection="plan_periods", index="period_index", edit=EDIT_PERIOD, kind="PERIOD",
               empty=tr("No period yet: add the periods from first to last"), editable=editable)
    _draw_list(layout, shown, width, title=tr("Fronts"), section="show_plan_fronts", list_id="fronts", collection="plan_fronts", index="front_index", edit=EDIT_FRONT, kind="FRONT",
               empty=tr("No front yet: add the fronts that advance in the periods"), editable=editable)
    _draw_list(layout, shown, width, title=tr("Fills and dumps"), section="show_plan_fills", list_id="fills", collection="plan_fills", index="fill_index", edit=EDIT_FILL, kind="FILL",
               empty=tr("No fill or dump yet: declare the surface that each period leaves"), editable=editable)
    _draw_figures(layout, shown, width, editable=editable)
    for note in shown.plan_notes:
        if note.alert or shown.show_plan_figures:  # lo que falta, siempre; lo que explica las cifras, con ellas (T59: la ventana cabe)
            _wrapped(layout, note.name, width, alert=note.alert, icon="ERROR" if note.alert else "INFO")


class GEOBLENDER_UL_res_plan_items(bpy.types.UIList):
    """Rows of the lists of the advances plan: the name that you gave each one"""

    bl_idname = ITEMS_LIST

    def draw_item(self, context: Any, layout: Any, data: Any, item: Any, icon: int, active_data: Any, active_propname: str, index: int = 0, flt_flag: int = 0) -> None:
        row = layout.row(align=True)
        row.label(text=item.name or NOT_SHOWN, icon="ERROR" if item.alert else "NONE", translate=False)


class GEOBLENDER_UL_res_plan_picks(bpy.types.UIList):
    """Phases that a front can take: tick the ones of its domain"""

    bl_idname = PICKS_LIST

    def draw_item(self, context: Any, layout: Any, data: Any, item: Any, icon: int, active_data: Any, active_propname: str, index: int = 0, flt_flag: int = 0) -> None:
        layout.prop(item, "chosen", text=item.name, translate=False)


class GEOBLENDER_PT_res_plan(bpy.types.Panel):
    """Advances plan: periods, fronts, fills and dumps, production and restoration, each figure with its type"""

    bl_idname = PLAN_PANEL
    bl_label = "Advances plan"
    bl_category = core_panel.PANEL_LABEL
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_translation_context = TRANSLATION_CONTEXT
    bl_order = PLAN_ORDER
    bl_options = {"DEFAULT_CLOSED"}
    bl_ui_units_x = PLAN_UNITS  # su ancho como ventana (wm.call_panel)

    @classmethod
    def poll(cls, _context: Any) -> bool:
        return project_session.current() is not None

    def draw(self, context: Any) -> None:
        draw_plan(self.layout, context, popover=bool(getattr(self, "is_popover", False)))


def localize() -> None:
    """La pestaña y el título del panel en el idioma de la interfaz (antes de registrar)."""
    GEOBLENDER_PT_res_plan.bl_category = tr("Scheduling")
    GEOBLENDER_PT_res_plan.bl_label = tr("Advances plan")


def install() -> None:
    """Pone la escucha de los indicadores de la procedencia (:func:`on_project_read`; una sola vez)."""
    from . import provenance

    provenance.add_change_listener(on_project_read)


def uninstall() -> None:
    """Quita lo que puso :func:`install` y olvida lo leído y su temporizador."""
    from . import provenance

    provenance.remove_change_listener(on_project_read)
    forget_plan()


# En orden de registro (la lista, antes del panel que la dibuja).
classes: tuple[type, ...] = (GEOBLENDER_UL_res_plan_items, GEOBLENDER_UL_res_plan_picks, GEOBLENDER_PT_res_plan)
