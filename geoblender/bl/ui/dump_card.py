# SPDX-License-Identifier: GPL-3.0-or-later
"""La ficha de un destino del estéril en la barra N «Entidad» y «Elemento activo» (spec 031, T26; HU-031-1, HU-031-2; RF-031-19, RF-031-20, RF-031-07, RF-031-08, RF-031-14, RF-031-18; RF-015-25; UI-08,
UI-09, UI-13, UI-25, UI-31, UI-36; plan 031 §5.5; ADR-0035).

:func:`dump_card_lines` es lo propio del tipo ``dump`` que añade :func:`bl.ui.des_panels._type_lines` a lo de cualquier entidad (el estado con su causa, los parámetros con su insignia y su origen, la
cadena, lo que se apoya y las cifras): lo que la barra N dice de **un destino**, **leído de lo guardado** (``design.dump_card`` y ``reserves.balance_card``; nada se calcula ni se escribe aquí, como la
ficha de la corta, :mod:`bl.ui.pit_panels`):

- su **tipo** (escombrera exterior o relleno de hueco), su **prioridad** («1 se rellena primero») y su **cierre** (a la capacidad máxima o a un volumen), cada uno con su insignia de tipo y «sin confirmar»;
- sus **cifras** CALCULADO —el volumen, el área, la altura máxima y los bancos de su superficie y su capacidad— y, de un **relleno de hueco**, la capacidad **por periodo** con «la capacidad de un hueco
  cuenta al final del periodo» (solo la del hueco ya excavado hasta él);
- lo que **las restricciones le quitan** (el área de su perímetro y la capacidad, por zona en los hallazgos) y las **depresiones creadas**, con su **causa** cuando hay zonas rodeadas de relleno: una zona
  «sin relleno» o un intocable dentro del perímetro **crean** una depresión (RF-031-08: es un hallazgo; Geoblender no añade un desagüe ni corrige la superficie);
- su **sitio en el balance** de la versión donde se mira (UI-25): lo colocado, la capacidad y lo libre, el déficit o lo que cabe y el K máximo admisible con el que todavía cabe, **«obsoleto» con su
  causa** y **la hipótesis que cerró o abrió el balance**, con su motivo, su tipo y quién lo decidió;
- sus **hallazgos**, cada uno en alerta y, si es de un sitio, **con su «Ir a»** (``ROW_PLACE``), con el texto escrito con los valores guardados y **sin ninguna clave interna** (UI-08: un tope sin
  declarar dice el nombre de su parámetro).

Los números, con **un formato por magnitud** (UI-07: m³ y m² sin decimales y con miles, alturas y cotas con dos, K con dos). Perezoso: ``design.dump_card`` y ``reserves.balance_card`` se importan al leer
(habilitar no los carga: RNF-001-03).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any

from ...core.i18n import format_number, language, tr
from ...core.params import ParamKind
from . import constraint_panels, des_panels, dump_panels, provenance
from .res_panels import NOT_SHOWN
from .view_panels import ROW_FIELD, ROW_HEADING, ROW_NONE, CardLine

__all__ = ["balance_lines", "dump_card_lines"]

_CALCULATED = provenance.badge(ParamKind.CALCULADO)
HOLE_NOTE = "des.dump_hole_capacity_end"
"""La nota de un relleno de hueco: su capacidad cuenta al final del periodo (RF-031-18); la ficha la dice una vez, junto a la capacidad por periodo."""


def _num(value: float | None, decimals: int = 0) -> str:
    return NOT_SHOWN if value is None else format_number(value, decimals)


def _calculated(text: str) -> str:
    """``text`` con la insignia de tipo CALCULADO: lo que da un cálculo no es un dato de una persona."""
    return f"{text} {_CALCULATED}"


def _stored(stored: Any, name: str) -> Any:
    return stored.get(name) if hasattr(stored, "get") else None


def _place_line(text: str, place: tuple[float, float], area_m2: float, *, alert: bool) -> CardLine:
    """Una fila con su «Ir a» (``ROW_PLACE``: ``x;y;radio`` de ``place_of``, el de las listas de la accesibilidad y de los hallazgos de la corta)."""
    return CardLine(des_panels.ROW_PLACE, text, alert=alert, uid=";".join(constraint_panels.place_of(place[0], place[1], area_m2)))


def _identity_lines(stored: Any) -> list[CardLine]:
    """El tipo del destino, su prioridad y su cierre, cada uno con su insignia de tipo (ADOPTADO o HIPÓTESIS) y «sin confirmar» (UI-03; RF-031-01)."""
    kind, priority, closing = _stored(stored, "kind"), _stored(stored, "priority"), _stored(stored, "closing")
    kind_text = NOT_SHOWN if kind is None or kind.value is None else des_panels._choice_label("kind", kind.value) or str(kind.value)  # noqa: SLF001 - el nombre de la lista cerrada, como en los parámetros
    number = None if priority is None or priority.value is None else format_number(float(priority.value), 0)
    text = tr("Type «{kind}» · priority {priority} (1 is filled first)", kind=kind_text, priority=NOT_SHOWN if number is None else number)
    lines = [CardLine(ROW_FIELD, des_panels._badged(text, priority) if priority is not None and priority.value is not None else text)]  # noqa: SLF001 - la misma insignia que los parámetros
    if closing is not None and closing.value is not None:
        if str(closing.value) == "volume":
            target = _stored(stored, "target_volume_m3")
            volume = NOT_SHOWN if target is None or target.value is None else format_number(float(target.value), 0)
            text = tr("Closing: at a volume of {volume} m³", volume=volume)
        else:
            text = tr("Closing: at the maximum capacity")
        lines.append(CardLine(ROW_FIELD, des_panels._badged(text, closing)))  # noqa: SLF001
    return lines


def _figure_lines(facts: Any, name: str, periods: Mapping[str, str]) -> list[CardLine]:
    """Las cifras del destino (CALCULADO) y su capacidad: una sola, o **una por periodo** en un relleno de hueco, cada periodo por su nombre (``periods``: código → nombre; T51, H3R-4), con «la capacidad de un
    hueco cuenta al final del periodo»."""
    shown = language()
    got = facts.figures.get
    lines = [CardLine(ROW_FIELD, _calculated(tr("Volume {volume} m³ · area {area} m² · maximum height {height} m · benches: {benches}", volume=_num(got("volume_m3")), area=_num(got("area_m2")),
                                                height=_num(got("height_max_m"), 2), benches=_num(got("benches")))))]
    if facts.capacities:
        lines.append(CardLine(ROW_HEADING, tr("Capacity by period")))
        lines += [CardLine(ROW_FIELD, _calculated(tr("Period «{period}»: {capacity} m³", period=periods.get(period, period), capacity=_num(capacity)))) for period, capacity in facts.capacities]
        from ...design.preview import Notice  # al usarlo: habilitar no lo carga

        lines.append(CardLine(ROW_FIELD, Notice(HOLE_NOTE, {"dump": name}).text(shown)))  # la capacidad de un hueco cuenta al final del periodo: se dice siempre y una vez
    elif got("crown_m") is not None:
        lines.append(CardLine(ROW_FIELD, _calculated(tr("Capacity {capacity} m³ · crown level {crown} m", capacity=_num(got("capacity_m3")), crown=_num(got("crown_m"), 2)))))
    else:
        lines.append(CardLine(ROW_FIELD, _calculated(tr("Capacity {capacity} m³", capacity=_num(got("capacity_m3"))))))
    return lines


def _restriction_lines(facts: Any) -> list[CardLine]:
    """Lo que las restricciones le quitan (RF-031-07) y las depresiones que crea (RF-031-08), con **la causa** de una depresión rodeada de zonas que no se rellenan."""
    got = facts.figures.get
    lines: list[CardLine] = []
    if got("lost_area_m2"):
        lines.append(CardLine(ROW_FIELD, _calculated(tr("The restrictions take {area} m² of the perimeter and {capacity} m³ of capacity", area=_num(got("lost_area_m2")),
                                                       capacity=_num(got("lost_m3"))))))
    else:
        lines.append(CardLine(ROW_NONE, tr("No restriction takes anything from the perimeter")))
    count = int(got("depressions") or 0)
    if count == 0:
        lines.append(CardLine(ROW_NONE, tr("The fill creates no closed depression")))
        return lines
    text = (tr("The fill creates 1 closed depression of {volume} m³", volume=_num(got("depression_m3"))) if count == 1
            else tr("The fill creates {count} closed depressions of {volume} m³ in all", count=format_number(count, 0), volume=_num(got("depression_m3"))))
    lines.append(CardLine(ROW_FIELD, _calculated(text), alert=True))
    if facts.zone_cause:
        lines.append(CardLine(ROW_FIELD, tr("The zones inside the perimeter that are not filled ({zones}) are surrounded by fill: that is the probable cause of the depressions. Geoblender adds no "
                                            "drain and does not correct the surface: check the profile, the support or the sinks", zones=", ".join(f"«{name}»" for name in facts.zones)), alert=True))
    return lines


def balance_lines(project: Any, conn: sqlite3.Connection, version: Any, code: str) -> list[CardLine]:
    """El sitio del destino ``code`` en el balance vigente de su versión (``reserves.balance_card``; UI-25): por balance, su nombre, **si está al día o «obsoleto» con su causa** (en alerta), lo
    colocado, la capacidad y lo libre, el déficit (en alerta) o que el estéril cabe y el K máximo admisible **con el que todavía cabe**, y **la hipótesis** que cerró o abrió el balance (en alerta),
    con su motivo, su tipo y quién la decidió. Sin versión (un destino del proyecto) o sin balance que lo incluya, lo dice (UI-13)."""
    from ...reserves import balance_card

    shown = language()
    found = balance_card.read_dump_balances(conn, version.uid, code, language=shown) if version is not None else ()
    if not found:
        return [CardLine(ROW_NONE, tr("No balance of this version includes this dump: «Earth balance…» lays out where the waste goes"))]
    lines: list[CardLine] = []
    for item in found:
        lines.append(CardLine(ROW_HEADING, tr("Earth balance «{name}»", name=item.name)))
        lines.append(CardLine(ROW_FIELD, tr("Out of date: {cause}", cause=item.stale_cause), alert=True) if item.stale_cause else CardLine(ROW_FIELD, tr("Up to date")))
        lines.append(CardLine(ROW_FIELD, _calculated(tr("In this balance: placed {placed} m³ of {capacity} m³ · free {free} m³", placed=_num(item.placed_m3), capacity=_num(item.capacity_m3),
                                                       free=_num(item.free_m3)))))
        if item.deficit_m3 is None:
            lines.append(CardLine(ROW_FIELD, tr("The balance gives no deficit: a K is missing, and none is assumed"), alert=True))
        elif item.deficit_m3 > 0.0:
            lines.append(CardLine(ROW_FIELD, _calculated(tr("Deficit of the balance: {deficit} m³ (the waste does not fit in the dumps)", deficit=_num(item.deficit_m3))), alert=True))
        else:
            lines.append(CardLine(ROW_FIELD, _calculated(tr("The waste fits in the dumps"))))
        if item.k_max is not None:
            lines.append(CardLine(ROW_FIELD, _calculated(tr("Maximum admissible K: {kmax} (with which it still fits)", kmax=dump_panels.k_shown(item.k_max)))))
        if item.hypotheses:
            lines.append(CardLine(ROW_FIELD, tr("A hypothesis moved this balance (as recorded when it was recalculated):"), alert=True))
            lines += [CardLine(ROW_FIELD, text, alert=True) for text in item.hypotheses]
    return lines


def _finding_lines(facts: Any) -> list[CardLine]:
    """Los hallazgos, cada uno en alerta y con su «Ir a» si es de un sitio; los :data:`des_panels.LIST_LIMIT` primeros, con una nota que dice cuántos faltan."""
    shown = language()
    lines = [CardLine(ROW_HEADING, f"{tr('Findings')} ({len(facts.findings)})")]
    if not facts.findings:
        return [*lines, CardLine(ROW_NONE, tr("No findings: everything that was measured is within its limits"))]
    limit = des_panels.LIST_LIMIT
    for item in facts.findings[:limit]:
        text = item.text(shown)
        if item.place is None:
            lines.append(CardLine(ROW_FIELD, text, alert=True))
        else:
            lines.append(_place_line(text, item.place, item.area_m2 or 0.0, alert=True))
    if len(facts.findings) > limit:
        lines.append(CardLine(ROW_NONE, tr("… and {more} more findings (the whole list is in the findings of the dump)", more=len(facts.findings) - limit)))
    return lines


def dump_card_lines(project: Any, conn: sqlite3.Connection, version: Any, entry: Any, stored: Any) -> list[CardLine]:
    """Lo que dice la barra N de un **destino del estéril** (véase el módulo), **leído de lo guardado** de su operación vigente; nada se calcula. El estado del destino con su causa es el de cualquier
    entidad (:func:`des_panels._entity_state_line`); sus parámetros con su insignia y su origen y su cadena, los de :func:`des_panels.entity_card`. Sin informe en el proyecto, lo dice y no
    inventa cifras."""
    from ...design import dump_card
    from ...reserves import balance_card

    lines = [CardLine(ROW_HEADING, tr("Waste dump"))]
    facts = dump_card.read_dump_facts(conn, str(entry.operation_uid))
    if facts is None:
        return [*lines, CardLine(ROW_NONE, tr("The project has no report of this dump"))]
    record = entry.record
    lines += _identity_lines(stored)
    lines += _figure_lines(facts, str(record.name), balance_card.dump_period_names(conn, str(record.code)) if facts.capacities else {})
    lines += _restriction_lines(facts)
    shown = language()
    lines += [CardLine(ROW_FIELD, notice.text(shown), alert=notice.severity == "warning") for notice in facts.notices if notice.code != HOLE_NOTE]
    lines += balance_lines(project, conn, version, str(record.code))
    lines += _finding_lines(facts)
    return lines
