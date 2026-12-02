# SPDX-License-Identifier: GPL-3.0-or-later
"""Lo que el proyecto dice de una fase y de un avance para su ficha (spec 022, T37; HU-022-5; RF-022-30; RF-008-31; UI-07, UI-08, UI-25, UI-31; plan 022 §5.5; ADR-0034).

**Solo lee**: nada se calcula ni se escribe, y la ficha no abre ninguna superficie. Es el dominio de lectura de la ficha de «Elemento activo» de los objetos ``PHASE`` y ``ADVANCE``
(``bl.ui.plan_card``, que solo pone las líneas en la interfaz): de lo **guardado** de la operación vigente —la capa de fases ``res_phs_`` con el área y el perímetro de **su geometría**, el contorno
de cada avance ``res_pad_``, los hallazgos ``res_pfn_`` y ``res_afn_``, las cifras de la base de datos con su tipo y las tablas de los avances y de las toneladas— y de lo que dice la 008 de su estado.

- :func:`read_phase_facts` y :func:`read_advance_facts` leen **los hechos** (:class:`PhaseFacts`, :class:`AdvanceFacts`), ya en el idioma de Geoblender y con **un formato por magnitud** (UI-07: m, m²,
  ha, m³, t, %, años con dos decimales, fechas ``AAAA-MM-DD``, coma decimal); :func:`phase_entries` y :func:`advance_entries` los presentan como líneas (:class:`CardEntry`), sin leer nada.
  :func:`phase_card` y :func:`advance_card` hacen las dos cosas.
- **De una fase**: el nombre, el orden, el papel, si cuenta para la producción o es el resto, el área y el perímetro, los vértices, lo que gana o pierde, la partición con su versión, si está al día
  u **obsoleta con su causa**, **cada cifra con su insignia de tipo y sus marcas de hoy** y los hallazgos de esa fase, **cada uno con el lugar de su «Ir a»**.
- **De un avance** (un frente en un periodo): el periodo con su orden, las fechas y los años, la posición del frente, lo alcanzado, el objetivo y la diferencia, si el contorno está **fijado**, el
  estado con su causa, las cifras por material, por banco y las áreas a dos estados por fase de su operación y las toneladas (estéril × K, capacidad y déficit) con su tipo y sus marcas, **su MDT con
  las pistas que se le hayan grabado** (:func:`~reserves.advance_recompute.advance_tail`) y los hallazgos del avance con su «Ir a».

Ningún texto lleva una clave interna (UI-08): las fases se nombran por su nombre, el plan y la partición por el que les dio la persona y una superficie por su nombre legible. Python puro (nivel 10);
lo importa ``bl`` al usarlo, no al registrarse.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..core.datasets import registry as dataset_registry
from ..core.datasets.model import DatasetRecord
from ..core.i18n import format_number, language, tr, translate
from ..core.params.model import ParamKind
from ..core.provenance.contract import FIGURES
from ..core.provenance.stale import OPERATION, item_causes
from ..core.units import UNITS, symbol
from ..core.versions import read as versions_read
from ..core.views import card as core_card
from . import provenance as declared
from .advance_layer import ContourRow, read_contour_layer, read_finding_layer
from .cause_text import operation_text
from .phases_layer import PhaseLayerRow, read_finding_layer as read_phase_findings
from .phases_layer import read_phase_layer
from .plan_findings import SCOPE_ADVANCES, SCOPE_PHASES, PartitionCheck, advance_entry, phase_entry, read_partition_check
from .plan_store import read_plan
from .plan_format import quantity_text as plan_quantity_text
from .table import DECIMALS, quantity_text

__all__ = [
    "LIST_LIMIT",
    "ROW_FIELD",
    "ROW_FIGURE",
    "ROW_FINDINGS",
    "ROW_HEADING",
    "ROW_MARKS",
    "ROW_NONE",
    "ROW_PLACE",
    "AdvanceFacts",
    "CardEntry",
    "FigureGroup",
    "FigureLine",
    "FindingLine",
    "PhaseFacts",
    "advance_card",
    "advance_entries",
    "phase_card",
    "phase_entries",
    "read_advance_facts",
    "read_phase_facts",
]

ROW_FIELD = "field"
"""Una línea de dato de la ficha («Fase «A» · orden 1 …»)."""
ROW_HEADING = "heading"
"""El título de un apartado."""
ROW_FIGURE = "figure"
"""Una cifra con su insignia de tipo."""
ROW_MARKS = "marks"
"""Las marcas de hoy de las cifras de arriba (en alerta)."""
ROW_NONE = "none"
"""Un apartado vacío."""
ROW_PLACE = "place"
"""Una línea con su «Ir a»: lleva ``place`` (``x``, ``y`` absolutos y el área, m², para el radio)."""
ROW_FINDINGS = "findings"
"""Una línea con el enlace a la ventana de hallazgos (T44): lleva ``scope`` (``origen``, ``código``, ``versión`` y la fase o el periodo por los que se filtra)."""
LIST_LIMIT = 12
"""Las líneas de una lista larga (los bancos, los materiales) antes de «… y n más»."""
_HECTARE_M2 = 10_000.0
_FRONT_ALL = "*"
_BASE_KEYS = ("plan", "advance", "until", "front", "phase", "outside", "bench_z0", "bench_z1", "unit", "component")


@dataclass(frozen=True, slots=True)
class CardEntry:
    """Una línea de la ficha: su ``kind`` (``ROW_*``), su ``text`` (en el idioma de Geoblender, sin claves internas), si va en ``alert`` y, de una con «Ir a», su ``place`` ``(x, y, área m²)``; la que
    enlaza la ventana de hallazgos lleva su ``scope`` (T44)."""

    kind: str
    text: str
    alert: bool = False
    place: tuple[float, float, float] | None = None
    scope: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class FigureLine:
    """Una cifra de la ficha ya presentada: su ``label``, su ``value`` con la unidad y el formato de su magnitud, su ``kind`` (``MEDIDO``, ``CALCULADO``…) y sus ``marks`` de hoy (los textos)."""

    label: str
    value: str
    kind: str
    marks: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class FigureGroup:
    """Un apartado de cifras (de una operación): su ``heading``, sus ``lines`` (las primeras :data:`LIST_LIMIT`), cuántas más hay (``more``) y las ``marks`` que comparten (una vez por apartado)."""

    heading: str
    lines: tuple[FigureLine, ...]
    marks: tuple[str, ...] = ()
    more: int = 0


@dataclass(frozen=True, slots=True)
class FindingLine:
    """Un hallazgo: su ``text`` (el del hallazgo en el idioma de Geoblender: tipo, de quién es y lo que mide, ``FindingEntry.card_text``; no el guardado, que es solo español), su ``severity`` (``error`` o ``warning``), su lugar absoluto (``place``) y el ``area_m2`` que da el radio de «Ir a»."""

    text: str
    severity: str
    place: tuple[float, float] | None = None
    area_m2: float = 0.0


@dataclass(frozen=True, slots=True)
class PhaseFacts:
    """Lo guardado de una fase (véase el módulo): lo de su capa y sus cifras ya presentadas, el ``code`` de su partición y la ``version_uid`` de esta (para abrir su ventana de hallazgos) y la comprobación de
    la partición (``check``, T44: la suma de las áreas de sus fases frente al recinto, de lo guardado)."""

    name: str
    order: int
    role: str
    counts: bool
    rest: bool
    area: str
    area_ha: str
    perimeter: str
    parts: int
    vertices: int
    gain: str
    partition: str
    version: str
    stale: str | None
    live: bool
    figures: tuple[FigureLine, ...]
    findings: tuple[FindingLine, ...]
    code: str = ""
    version_uid: str = ""
    check: PartitionCheck | None = None


@dataclass(frozen=True, slots=True)
class AdvanceFacts:
    """Lo guardado de un avance (un frente en un periodo): lo de su contorno, su estado, sus cifras por apartado (``groups``), su MDT y sus hallazgos. ``order`` es el del periodo en el plan (``None`` si el
    plan ya no está); ``mdt_surface`` es el nombre legible de la última superficie de la cadena de pistas grabadas sobre su MDT (``""``: ninguna, el propio MDT)."""

    plan: str
    plan_name: str
    period: str
    period_name: str
    order: int | None
    front: str
    front_name: str
    start: str
    end: str
    years: str
    position: str
    reached: str
    target: str
    diff: str
    fixed: bool
    version: str
    stale: str | None
    tonnage_stale: str | None
    groups: tuple[FigureGroup, ...]
    mdt: str
    mdt_surface: str
    findings: tuple[FindingLine, ...]
    version_uid: str = ""


# --- Presentar ---------------------------------------------------------------------------------------------------------------------------


def _quantity(value: float, unit: str) -> str:
    """``value`` con el formato único de su magnitud (UI-07; T53): m² con dos decimales y m³ con uno (``reserves.plan_format``), las demás unidades de las tablas (``reserves.table``), las hectáreas y
    los años con dos decimales; lo adimensional, entero si lo es."""
    if unit in DECIMALS and unit != "-":
        return plan_quantity_text(value, unit)
    if unit == "ha":
        return f"{format_number(value, 2)} ha"
    if unit == "-":
        return format_number(value, 0) if float(value).is_integer() else quantity_text(value, unit)
    text = format_number(value, 2)
    return f"{text} {symbol(unit)}" if unit in UNITS else text


def _badge(kind: str) -> str:
    """La insignia de tipo de una cifra ([MED], [CAL], [ADO] o [HIP]), en el idioma de Geoblender (como ``bl.ui.provenance.badge``)."""
    if kind == ParamKind.MEDIDO:
        return tr("[MEA]")
    if kind == ParamKind.CALCULADO:
        return tr("[CAL]")
    if kind == ParamKind.ADOPTADO:
        return tr("[ADO]")
    return tr("[HYP]")


def _label(key: str, stored: str) -> str:
    """El nombre de una cifra en el idioma de Geoblender: el de su definición (``msgid`` con traducción) o el que se guardó."""
    found = FIGURES.get(key)
    return translate(language(), found.label_msgid) if found is not None and found.label_msgid else stored


def _line(label: str, value: float | None, unit: str, kind: str, marks: Sequence[str] = ()) -> FigureLine:
    return FigureLine(label, "—" if value is None else _quantity(value, unit), kind, tuple(marks))


def _date(value: Any) -> str:
    return str(value.isoformat() if hasattr(value, "isoformat") else value)


# --- Leer --------------------------------------------------------------------------------------------------------------------------------


def _settings(conn: sqlite3.Connection, operation_uid: str) -> Mapping[str, Any]:
    row = conn.execute("SELECT settings FROM gb_operation WHERE uid = ?", (operation_uid,)).fetchone()
    found = json.loads(row[0]) if row is not None and row[0] else {}
    return found if isinstance(found, dict) else {}


def _version_of(conn: sqlite3.Connection, record: DatasetRecord) -> Any:
    owner = versions_read.dataset_versions(conn, [record.uid]).get(record.uid, "")
    return versions_read.version(conn, owner) if owner else None


def _stale(conn: sqlite3.Connection, operation_uid: str) -> str | None:
    """La causa de que la operación no esté al día (el «Obsoleto: cambió …» de la 008), ``None`` si lo está."""
    if not operation_uid or not item_causes(conn, OPERATION, operation_uid):
        return None
    return operation_text(conn, operation_uid, language()) or tr("Out of date")  # con los datos internos por su nombre de persona (T41; UI-08)


def _name_of(record: DatasetRecord, family: str) -> str:
    """El código del plan o de la partición de un dato de la familia ``family`` (``res_pad_<código>``): lo que sigue a su prefijo."""
    prefix = declared.FAMILIES_BY_CODE[family].prefix
    return record.name.removeprefix(prefix)


def _phase_figures(project: Any, conn: sqlite3.Connection, record: DatasetRecord, phase: str) -> tuple[FigureLine, ...]:
    """Las cifras guardadas de la operación de la partición con el ámbito de la fase ``phase``, con su tipo y sus marcas de hoy."""
    found = core_card.dataset_figures(project, [record.uid], marks=True, conn=conn)
    if not found:
        return ()
    lines = []
    for figure in found[0].figures:
        if figure.scope.get("phase") != phase:
            continue
        marks = found[0].marks.get(figure.uid)
        lines.append(_line(_label(figure.key, figure.label), figure.value, figure.unit, str(figure.kind), () if marks is None else marks.texts(language=language())))
    return tuple(lines)


def _dataset_of(conn: sqlite3.Connection, family: str, code: str, version_uid: str) -> DatasetRecord | None:
    found = dataset_registry.get(conn, declared.dataset_name(family, code), version_uid=version_uid)
    return found if found is not None and found.live else None


def read_phase_facts(project: Any, conn: sqlite3.Connection, record: DatasetRecord, phase: str) -> PhaseFacts | None:
    """Lo guardado de la fase ``phase`` de la partición cuya capa ``res_phs_`` es ``record`` (véase el módulo), leído con ``conn``; ``None`` si la capa ya no la tiene. Solo lee; ``sqlite3.Error`` sigue."""
    rows = read_phase_layer(conn, record.locator)
    row: PhaseLayerRow | None = next((item for item in rows if item.name == phase), None)
    if row is None:
        return None
    settings = _settings(conn, record.operation_uid)
    version = _version_of(conn, record)
    code = _name_of(record, declared.PHASE_LAYER)
    gain = "" if row.gain_m2 is None else tr("Gains or loses {area} ({pct})", area=_quantity(row.gain_m2, "m2"), pct=_quantity(row.gain_pct or 0.0, "%"))
    findings: list[FindingLine] = []
    owner = "" if version is None else version.uid
    layer = _dataset_of(conn, declared.PHASE_FINDINGS, code, owner)
    if layer is not None:
        for item in read_phase_findings(conn, layer.locator):
            if phase in (item.phase, item.other):
                findings.append(FindingLine(phase_entry(item).card_text, item.severity, item.place, item.area_m2 or 0.0))
    return PhaseFacts(row.name, row.order, row.role, row.counts, row.rest, _quantity(row.area_m2, "m2"), _quantity(row.area_m2 / _HECTARE_M2, "ha"), _quantity(row.perimeter_m, "m"), row.parts,
                      row.vertices, gain, str(settings.get("name") or code), "" if version is None else version.code, _stale(conn, record.operation_uid), record.live,
                      _phase_figures(project, conn, record, phase), tuple(findings), code, owner, read_partition_check(project, conn, record, rows))


def _union(groups: Iterable[Sequence[str]]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(mark for marks in groups for mark in marks))


def _scope_text(item: Any, units: Mapping[tuple[str, str | None], str]) -> str:
    """De un valor de las tablas, de qué es (la fase, el material o el banco), con nombres y no con claves."""
    scope = item.scope
    parts: list[str] = []
    if "phase" in scope:
        parts.append(tr("phase {phase}", phase=scope["phase"]))
    elif "outside" in scope:
        parts.append(tr("outside the phases"))
    if "until" in scope:
        parts.append(tr("accumulated"))
    if "unit" in scope:
        name = units.get((str(scope["unit"]), scope.get("component")), "") or units.get((str(scope["unit"]), None), "") or str(scope["unit"])
        parts.append(name)
    if "bench_z0" in scope and "bench_z1" in scope:
        parts.append(tr("bench {low} to {high} m", low=format_number(float(scope["bench_z0"]), 2), high=format_number(float(scope["bench_z1"]), 2)))
    return " · ".join(parts)


def _values_line(item: Any, units: Mapping[tuple[str, str | None], str]) -> FigureLine:
    where = _scope_text(item, units)
    label = _label(item.key, item.label)
    return FigureLine(f"{label} · {where}" if where else label, "—" if item.value is None else _quantity(item.value, item.unit), item.kind, ())


def _group(heading: str, found: Sequence[Any], units: Mapping[tuple[str, str | None], str], limit: int = LIST_LIMIT) -> FigureGroup | None:
    if not found:
        return None
    lines = tuple(_values_line(item, units) for item in found[:limit])
    return FigureGroup(heading, lines, _union(item.marks for item in found), max(0, len(found) - limit))


def _advance_groups(data: Any, period: str, front: str, units: Mapping[tuple[str, str | None], str], magnitude: str) -> tuple[FigureGroup, ...]:
    """Los apartados de cifras del periodo ``period`` y el frente ``front`` de los datos tipo informe ``data`` (``advance_export.PlanReportData``): lo que guardan las tablas y las cifras, **sin
    cambiar ningún valor**."""
    def pick(keys: Iterable[str], **scope: Any) -> list[Any]:
        return [item for key in keys for item in data.select(key, **scope)]

    reached, target = f"res.advance_reached_{magnitude}", f"res.advance_target_{magnitude}"
    own = pick(("res.advance_position_m", reached, target, "res.advance_diff_pct"), advance=period, front=front)
    own += pick(("res.advance_end_date", "res.advance_years"), advance=period)
    whole = {"advance": period, "phase": None, "front": None, "outside": None, "unit": None}
    movement = pick(("res.cut_m3", "res.fill_m3", "res.net_m3", "res.advance_net_m3"), plan=data.plan, **{k: v for k, v in whole.items() if k not in ("unit",)}, unit=None)
    movement = [item for item in movement if "bench_z0" not in item.scope]
    by_material = [item for item in data.select("res.unit_volume_m3", advance=period, phase=None, front=None, outside=None) if "unit" in item.scope and "bench_z0" not in item.scope]
    by_material += [item for item in data.select("res.unit_t", advance=period, phase=None, front=None, outside=None) if "bench_z0" not in item.scope]
    by_bench = [item for item in data.select("res.cut_m3", benches=True, advance=period, phase=None, front=None, outside=None, unit=None) if "bench_z0" in item.scope]
    areas = pick(("res.affected_m2", "res.restored_m2", "res.unaffected_m2"), advance=period)
    tonnage = pick(("res.total_t", "res.useful_t", "res.waste_t", "res.waste_swollen_m3", "res.capacity_m3", "res.deficit_m3", "res.waste_ratio_m3", "res.waste_ratio_t"), advance=period,
                   phase=None, front=None, outside=None, unit=None)
    tonnage += pick(("res.waste_swollen_m3",), until=period, phase=None, front=None, outside=None)
    groups = [_group(tr("Front figures"), own, units), _group(tr("Movement of the period"), movement, units), _group(tr("By material"), by_material, units, 2 * LIST_LIMIT),
              _group(tr("By bench"), by_bench, units), _group(tr("Areas at two states"), areas, units), _group(tr("Tonnage, waste × K, capacity and deficit"), tonnage, units)]
    return tuple(group for group in groups if group is not None)


def read_advance_facts(project: Any, conn: sqlite3.Connection, record: DatasetRecord, period: str, front: str) -> AdvanceFacts | None:
    """Lo guardado del avance del frente ``front`` en el periodo ``period`` del plan cuyo contorno ``res_pad_`` es ``record`` (véase el módulo), leído con ``conn``; ``None`` si la capa ya no lo tiene.
    Sin las tablas de los avances (un proyecto que solo tiene el contorno), da el avance sin cifras por apartado. Solo lee; ``sqlite3.Error`` sigue."""
    row: ContourRow | None = next((item for item in read_contour_layer(conn, record.locator) if item.period == period and item.front == front), None)
    if row is None:
        return None
    version = _version_of(conn, record)
    owner = "" if version is None else version.uid
    code = _name_of(record, declared.ADVANCE_CONTOURS)
    settings = _settings(conn, record.operation_uid)
    stored = read_plan(project, code, conn=conn)
    order = None
    if stored is not None:
        order = next((number for number, item in enumerate(stored.periods, start=1) if item.code == period), None)
    groups: tuple[FigureGroup, ...] = ()
    table = _dataset_of(conn, declared.ADVANCE_TABLE, code, owner)
    if table is not None and version is not None:
        from .advance_export import plan_export  # al usarlo: lee las tablas con sus cifras y marcas

        export = plan_export(project, code, version=version.uid, language=language())
        units = {(item.unit, item.component): item.name for item in export.lithologies}
        groups = _advance_groups(export.report, period, front, units, export.magnitude)
    tonnage = _dataset_of(conn, declared.ADVANCE_TONNAGE_TABLE, code, owner)
    mdt = declared.dataset_name(declared.ADVANCE_SURFACE, f"{code}_{period}")
    surface = ""
    if version is not None and dataset_registry.get(conn, mdt, version_uid=owner) is not None:
        from .advance_recompute import advance_tail  # al usarlo: habilitar no lo carga

        tail = advance_tail(project, version.uid, code, period)
        found = dataset_registry.get(conn, tail, version_uid=owner)
        surface = core_card.readable_name(tail) if tail != mdt and found is not None else ""
    findings: list[FindingLine] = []
    layer = _dataset_of(conn, declared.ADVANCE_FINDINGS, code, owner)
    if layer is not None:
        for item in read_finding_layer(conn, layer.locator):
            if item.advance in ("", period) and item.front in ("", front, _FRONT_ALL):
                findings.append(FindingLine(advance_entry(item, {period: row.period_name or period}, {front: row.front_name or front}).card_text, item.severity, item.place, item.area_m2 or 0.0))
    reached, target = _quantity(row.reached, row.magnitude), _quantity(row.target, row.magnitude)
    return AdvanceFacts(code, str(settings.get("name") or (stored.name if stored is not None else code)), period, row.period_name or period, order, front, row.front_name or front,
                        _date(row.start_date), _date(row.end_date), _quantity(row.years, "yr"), _quantity(row.position_m, "m"), reached, target, _quantity(row.diff_pct, "%"), row.fixed,
                        "" if version is None else version.code, _stale(conn, record.operation_uid), None if tonnage is None else _stale(conn, tonnage.operation_uid), groups,
                        mdt if mdt else "", surface, tuple(findings), owner)


# --- Presentar como líneas ------------------------------------------------------------------------------------------------------------------


def _findings(found: Sequence[FindingLine], none: str, scope: tuple[str, ...] = (), limit: int = LIST_LIMIT) -> list[CardEntry]:
    """Los hallazgos de la ficha: su título con cuántos hay, cada uno con su lugar y, tras ellos, el enlace a la ventana de hallazgos (T44: con ``scope`` —origen, código, versión y la fase o el periodo—;
    sin él, o sin hallazgos, ninguno)."""
    entries = [CardEntry(ROW_HEADING, f"{tr('Findings')} ({len(found)})")]
    if not found:
        return [*entries, CardEntry(ROW_NONE, none)]
    for item in found[:limit]:
        entries.append(CardEntry(ROW_PLACE, item.text, True, None if item.place is None else (item.place[0], item.place[1], item.area_m2)) if item.place is not None
                       else CardEntry(ROW_FIELD, item.text, True))
    if len(found) > limit:
        entries.append(CardEntry(ROW_NONE, tr("… and {more} more findings (the whole list is in the findings layer)", more=len(found) - limit)))
    if scope:
        entries.append(CardEntry(ROW_FINDINGS, tr("Show the findings…"), scope=scope))
    return entries


def _state(cause: str | None, *, live: bool = True) -> CardEntry:
    if not live:
        return CardEntry(ROW_FIELD, tr("Replaced: it is not the current result of its version"), True)
    if cause is not None:
        return CardEntry(ROW_FIELD, cause, True)
    return CardEntry(ROW_FIELD, tr("Up to date"))


def phase_entries(facts: PhaseFacts) -> tuple[CardEntry, ...]:
    """Las líneas de la ficha de ``facts`` (véase el módulo): primero lo de la fase y su estado, luego sus cifras con tipo y marcas y sus hallazgos. No lee nada."""
    entries = [CardEntry(ROW_FIELD, tr("Phase «{name}» · order {order} · role: {role}", name=facts.name, order=facts.order, role=facts.role)),
               CardEntry(ROW_FIELD, tr("Counts for the production") if facts.counts else tr("Does not count for the production"))]
    if facts.rest:
        entries.append(CardEntry(ROW_FIELD, tr("It is the rest of the enclosure")))
    entries.append(CardEntry(ROW_FIELD, tr("Area {area} ({ha}) · perimeter {perimeter}", area=facts.area, ha=facts.area_ha, perimeter=facts.perimeter)))
    entries.append(CardEntry(ROW_FIELD, tr("Parts: {parts} · vertices: {vertices}", parts=format_number(facts.parts, 0), vertices=format_number(facts.vertices, 0))))
    if facts.gain:
        entries.append(CardEntry(ROW_FIELD, facts.gain))
    entries.append(CardEntry(ROW_FIELD, tr("Partition «{name}» · version {version}", name=facts.partition, version=facts.version or "—")))
    entries.append(_state(facts.stale, live=facts.live))
    if facts.check is not None:  # la comprobación de la partición, con su estado y su causa a la vista (RF-022-30, UI-25), en texto y no solo en color (UI-31)
        entries.append(CardEntry(ROW_FIELD, facts.check.text, facts.check.ok is not True))
    entries.append(CardEntry(ROW_HEADING, tr("Figures of the phase")))
    if not facts.figures:
        entries.append(CardEntry(ROW_NONE, tr("No figures recorded")))
    shared = len({figure.marks for figure in facts.figures}) == 1  # las mismas marcas en todas: una vez, tras la lista
    for figure in facts.figures:
        entries.append(CardEntry(ROW_FIGURE, f"{_badge(figure.kind)} {figure.label}: {figure.value}"))
        if figure.marks and not shared:
            entries.append(CardEntry(ROW_MARKS, ", ".join(figure.marks), True))
    if shared and facts.figures[0].marks:
        entries.append(CardEntry(ROW_MARKS, ", ".join(facts.figures[0].marks), True))
    entries += _findings(facts.findings, tr("No findings of this phase"), (SCOPE_PHASES, facts.code, facts.version_uid, facts.name) if facts.code and facts.version_uid else ())
    return tuple(entries)


def advance_entries(facts: AdvanceFacts) -> tuple[CardEntry, ...]:
    """Las líneas de la ficha de ``facts`` (véase el módulo): el periodo y el frente, las fechas, la posición, lo alcanzado, el objetivo y la diferencia, el estado del contorno y de la operación, el MDT,
    las cifras por apartado (cada uno con su tipo y sus marcas) y los hallazgos. No lee nada."""
    order = "" if facts.order is None else f" · {tr('order')} {facts.order}"
    entries = [CardEntry(ROW_FIELD, tr("Advance «{period}»{order} of plan «{plan}» · front «{front}»", period=facts.period_name, order=order, plan=facts.plan_name, front=facts.front_name)),
               CardEntry(ROW_FIELD, tr("From {start} to {end} · {years}", start=facts.start, end=facts.end, years=facts.years)),
               CardEntry(ROW_FIELD, tr("Position of the front: {position} · reached {reached} of {target} · difference {diff}", position=facts.position, reached=facts.reached,
                                       target=facts.target, diff=facts.diff)),
               CardEntry(ROW_FIELD, tr("Contour: fixed by hand") if facts.fixed else tr("Contour: calculated by Geoblender")),
               _state(facts.stale)]
    if facts.tonnage_stale is not None:
        entries.append(CardEntry(ROW_FIELD, tr("Tonnage: {cause}", cause=facts.tonnage_stale), True))
    if facts.mdt:
        entries.append(CardEntry(ROW_FIELD, tr("MDT of the advance with tracks or platforms on it: «{surface}», the last surface of its chain", surface=facts.mdt_surface) if facts.mdt_surface
                                 else tr("MDT of the advance: it has no tracks or platforms on it")))
    if not facts.groups:
        entries.append(CardEntry(ROW_HEADING, tr("Figures of the advance")))
        entries.append(CardEntry(ROW_NONE, tr("No figures recorded")))
    for group in facts.groups:
        entries.append(CardEntry(ROW_HEADING, group.heading))
        entries += [CardEntry(ROW_FIGURE, f"{_badge(line.kind)} {line.label}: {line.value}") for line in group.lines]
        if group.more:
            entries.append(CardEntry(ROW_NONE, tr("… and {more} more (all of them are in the table of the plan)", more=group.more)))
        if group.marks:
            entries.append(CardEntry(ROW_MARKS, ", ".join(group.marks), True))
    entries += _findings(facts.findings, tr("No findings of this advance"), (SCOPE_ADVANCES, facts.plan, facts.version_uid, facts.period) if facts.plan and facts.version_uid else ())
    return tuple(entries)


def phase_card(project: Any, conn: sqlite3.Connection, record: DatasetRecord, phase: str) -> tuple[CardEntry, ...]:
    """La ficha de la fase ``phase`` de la partición ``record`` (``res_phs_``): :func:`read_phase_facts` y :func:`phase_entries`; si la partición ya no tiene la fase, una línea en alerta que lo dice."""
    facts = read_phase_facts(project, conn, record, phase)
    if facts is None:
        return (CardEntry(ROW_FIELD, tr("The partition no longer has the phase «{name}»", name=phase), True),)
    return phase_entries(facts)


def advance_card(project: Any, conn: sqlite3.Connection, record: DatasetRecord, period: str, front: str) -> tuple[CardEntry, ...]:
    """La ficha del avance del frente ``front`` en el periodo ``period`` del plan ``record`` (``res_pad_``): :func:`read_advance_facts` y :func:`advance_entries`; si el plan ya no lo tiene, una línea
    en alerta que lo dice."""
    facts = read_advance_facts(project, conn, record, period, front)
    if facts is None:
        return (CardEntry(ROW_FIELD, tr("The plan no longer has this advance"), True),)
    return advance_entries(facts)
